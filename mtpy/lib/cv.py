import cv2
import numpy as np
import os
import pandas as pd
from roboflow import Roboflow
import torch
import transformers
import supervision as sv
from tqdm import tqdm
from ultralytics import YOLO

from abc import ABC, abstractmethod
from typing import Any, Optional
from typing_extensions import Self

from ..core.app import App
from ..core.utils.dataviz import get_color_map


class Detections(sv.Detections):

    classes: dict = {}
    class_name: Optional[np.ndarray] = None

    @classmethod
    def create(cls, detections: sv.Detections):
        return cls(
            xyxy=detections.xyxy,
            mask=detections.mask,
            confidence=detections.confidence,
            class_id=detections.class_id,
            tracker_id=detections.tracker_id,
            data=detections.data
        )

    def __post_init__(self):
        super().__post_init__()

        self.classes = {}
        if 'class_name' in self.data:
            for i, name in enumerate(self.data['class_name']):
                id = self.class_id[i]
                if id not in self.classes:
                    self.classes[id] = name
        
        self.class_name = np.array([self.classes.get(id, str(id)) for id in self.class_id])

    def to_numpy(self):
        return np.hstack((
            self.xyxy,
            self.confidence[:, np.newaxis],
            self.class_id[:, np.newaxis],
            self.tracker_id[:, np.newaxis] if self.tracker_id is not None else np.zeros((len(self.xyxy), 1))
        ))

    def to_pandas(self):
        df = pd.DataFrame(
            self.to_numpy(),
            columns=['x1', 'y1', 'x2', 'y2', 'confidence', 'class_id', 'track_id']
        )
        df['class_name'] = df['class_id'].map(self.classes)

        return df

    def to_mask(self, image: np.ndarray):
        mask = np.ones(image.shape[:2], dtype=image.dtype)

        if self.mask is not None:
            mask[np.any(self.mask, axis=0)] = 0
        else:
            for x1, y1, x2, y2 in self.xyxy.round().astype(int):
                mask[y1:y2, x1:x2] = 0

        return mask
    
    def perspective_from_tvcalib(self, M: np.ndarray, pitch_length: int = 105, pitch_width: int = 68):
        S = np.eye(3)
        S[1, 1] = -1

        T = np.eye(3)
        T[0, 2] = pitch_length / 2
        T[1, 2] = -pitch_width / 2

        return S @ (T @ M)
    
    def perspective_transform(self, M: np.ndarray):
        points = self.xyxy[:, -2:].astype(float)[np.newaxis, :]
        dst = cv2.perspectiveTransform(points, M)

        return dst


class Detector(ABC):

    def __init__(
        self,
        verbose: int = 0,
        path: Optional[str] = None
    ):
        if type(self) is Detector:
            raise TypeError('Abstract class should not be instantiated.')

        self.device = (
            'cuda'
            if torch.cuda.is_available()
            else 'mps'
            if torch.backends.mps.is_available()
            else 'cpu'
        )

        self.verbose = verbose  # Print progress
        self.path = path or os.getcwd()  # Path to store model files

        # Colors
        self.colors: list = get_color_map()
        self.palette: sv.ColorPalette = sv.ColorPalette.from_hex(self.colors)

        # Annotators
        self.box_annot = sv.BoxAnnotator(
            color=self.palette,
            thickness=2
        )
        self.mask_annot = sv.MaskAnnotator(
            color=self.palette
        )
        self.label_annot = sv.LabelAnnotator(
            color=self.palette,
            text_color=sv.Color.WHITE,
            text_padding=5,
            text_thickness=1
        )
        self.trace_annot = sv.TraceAnnotator(
            color=self.palette
        )

    @abstractmethod
    def load(self, model: Any, **kwargs) -> Self:
        pass

    @abstractmethod
    def detect(self, image: np.ndarray, **kwargs) -> Detections:
        pass

    def is_loaded(self) -> bool:
        return self.model is not None

    def apply_mask(
        self,
        image: np.ndarray,
        mask: np.ndarray
    ) -> np.ndarray:
        return cv2.bitwise_and(image, image, mask=mask)

    def draw_detections(
        self,
        image: np.ndarray,
        detections: Detections,
        box: bool = False,
        mask: bool = False,
        label: bool = False,
        trace: bool = False
    ) -> np.ndarray:
        if detections.mask is None:
            mask = False
        if detections.tracker_id is None:
            trace = False
        if not any([mask, label, trace]):
            box = True

        if box:
            image = self.box_annot.annotate(scene=image.copy(), detections=detections)

        if mask:
            image = self.mask_annot.annotate(scene=image.copy(), detections=detections)

        if label:
            if detections.tracker_id is not None:
                labels = [
                    '#{} {} {}%'.format(id, name, round(conf * 100))
                    for id, name, conf in zip(
                        detections.tracker_id,
                        detections.class_name,
                        detections.confidence
                    )
                ]
            else:
                labels = [
                    '{} {}%'.format(name, round(conf * 100))
                    for name, conf in zip(detections.class_name, detections.confidence)
                ]
            image = self.label_annot.annotate(scene=image.copy(), detections=detections, labels=labels)

        if trace:
            image = self.trace_annot.annotate(scene=image.copy(), detections=detections)

        return image

    def process_video(
        self,
        src_path: str,
        tgt_path: str,
        stride: int = 1,
        start: int = 0,
        end: Optional[int] = None,
        track: bool = False,
        smooth: bool = False,
        box: bool = False,
        mask: bool = False,
        label: bool = False,
        trace: bool = False
    ):
        vinfo = sv.VideoInfo.from_video_path(video_path=src_path)

        if end is None:
            end = vinfo.total_frames

        generator = sv.get_video_frames_generator(
            source_path=src_path,
            stride=stride,
            start=start,
            end=end
        )
        n_frames = end - start

        if track:
            tracker = sv.ByteTrack(lost_track_buffer=self.params.get('lost_track_buffer', 150))
            tracker.reset()
            if smooth:
                smoother = sv.DetectionsSmoother()

        with sv.VideoSink(target_path=tgt_path, video_info=vinfo) as sink:
            for image in tqdm(generator, total=n_frames):
                detections = self.detect(image)

                if track:
                    detections = tracker.update_with_detections(detections)
                    if smooth:
                        detections = smoother.update_with_detections(detections)
                    detections = Detections.create(detections)
                
                image = self.draw_detections(
                    image,
                    detections,
                    mask=mask,
                    box=box,
                    label=label,
                    trace=trace
                )

                sink.write_frame(image)


class YoloDetector(Detector):

    def load(
        self,
        model: str | YOLO
    ) -> Self:
        if isinstance(model, str):
            self.model = YOLO(
                f'{self.path}/{model}',
                verbose=self.verbose > 0
            )
        else:
            self.model = model

        return self

    def detect(
        self,
        image: np.ndarray,
        confidence: float = 0.2,
        overlap: float = 0.7,
        size: int = 1280
    ) -> Detections:
        results = self.model(
            image,
            conf=confidence,
            iou=overlap,
            imgsz=size,
            verbose=False
        )[0]

        return Detections.from_ultralytics(results)


class RoboflowDetector(Detector):

    def load(
        self,
        model: str
    ) -> Self:
        api_key = App.get_().config.football.roboflow.api_key
        project, version = model.rsplit('/', 1)

        self.model = Roboflow(api_key).workspace().project(project).version(int(version)).model

        return self

    def detect(
        self,
        image: np.ndarray,
        confidence: float = 20,
        overlap: float = 70
    ) -> Detections:
        results = self.model.predict(
            image,
            confidence=confidence,
            overlap=overlap
        ).json()

        return Detections.from_inference(results)


class DetrDetector(Detector):

    def __init__(
        self,
        verbose: int = 0,
        path: Optional[str] = None
    ):
        super().__init__(verbose=verbose, path=path)

        self.processor = None

    def load(
        self,
        model: str
    ) -> Self:
        model_path = f'{self.path}/{model}'
        model_name = model_path if os.path.exists(model_path) else model

        self.processor = transformers.DetrImageProcessor.from_pretrained(model_name)
        self.model = transformers.DetrForObjectDetection.from_pretrained(model_name)

        if model_name != model_path:
            os.makedirs(os.path.dirname(model_path), exist_ok=True)
            self.processor.save_pretrained(model_path)
            self.model.save_pretrained(model_path)

        return self

    def detect(
        self,
        image: np.ndarray,
        threshold: float = 0.7
    ) -> Detections:
        inputs = self.processor(images=image, return_tensors='pt')

        with torch.no_grad():
            outputs = self.model(**inputs)

        target_sizes = torch.tensor([image.shape[:2]])
        results = self.processor.post_process_object_detection(
            outputs=outputs,
            threshold=threshold,
            target_sizes=target_sizes
        )[0]

        return Detections.from_transformers(results, id2label=self.model.config.id2label)
