import random
from pathlib import Path

import json
import numpy as np
import kornia
import torch
from torch.utils.data import Dataset
import torchvision.transforms as T
from PIL import Image
from torchvision.models.segmentation import deeplabv3_resnet101

from SoccerNet.Evaluation.utils_calibration import SoccerPitch
from .cam_modules import SNProjectiveCamera
from .sncalib_dataset import split_circle_central

from .utils.objects_3d import Abstract3dModel


def load_annotated_points(hparams, image_id, object3d):
    # load annotations from file
    file_points_raw = (
        Path(hparams["dataset"]["extremities_annotations"])
        / f'{hparams["dataset"]["extremities_prefix"]}{image_id}.json'
    )
    if not file_points_raw.exists():
        raise FileNotFoundError(file_points_raw)
    with open(file_points_raw) as fr:
        keypoints_raw = json.load(fr)

    # select according to pre-processing
    x_dict = InferenceDatasetCalibration.prepare_per_sample(
        keypoints_raw,
        object3d,
        hparams["dataset"]["num_points_on_line_segments"],
        hparams["dataset"]["num_points_on_circle_segments"],
        hparams["image_width"],
        hparams["image_height"]
    )
    points_line = x_dict["lines__px_projected_selection_shuffled"]
    points_circle = x_dict["circles__px_projected_selection_shuffled"]
    print(f"{points_line.shape=}, {points_circle.shape=}")

    return points_line, points_circle


def get_camera_from_per_sample_output(sample: dict, lens_dist: bool):
    phi_dict = {
        k: torch.Tensor(v).unsqueeze(0)
        for k, v in {
            'aov': [sample['aov_radian']],
            'c_x': [sample['position_meters'][0]],
            'c_y': [sample['position_meters'][1]],
            'c_z': [sample['position_meters'][2]],
            'pan': np.deg2rad([sample['pan_degrees']]),
            'tilt': np.deg2rad([sample['tilt_degrees']]),
            'roll': np.deg2rad([sample['roll_degrees']])
        }.items()
    }

    psi = torch.tensor(sample['radial_distortion'][:2]) if lens_dist else None
    image_width = (
        int(sample['principal_point'][0] * 2)
        if 'image_width' not in sample
        else sample['image_width']
    )
    image_height = (
        int(sample['principal_point'][1] * 2)
        if 'image_height' not in sample
        else sample['image_height']
    )

    return SNProjectiveCamera(
        phi_dict,
        psi,
        sample['principal_point'],
        image_width,
        image_height,
        nan_check=False,
    )


class InferenceSegmentationModel:

    def __init__(
        self,
        checkpoint: str,
        device: str
    ):
        self.device = device
        self.model = deeplabv3_resnet101(
            num_classes=len(SoccerPitch.lines_classes) + 1,
            aux_loss=True
        )

        self.model.load_state_dict(
            torch.load(
                checkpoint,
                map_location=torch.device(device)
            )['model'],
            strict=False
        )
        self.model.to(self.device)
        self.model.eval()

    def inference(self, img_batch: torch.Tensor):
        return self.model(img_batch)['out'].argmax(1)


class InferenceDatasetSegmentation(Dataset):

    def __init__(
        self,
        images: dict[str, np.ndarray]
    ):
        super().__init__()

        self.image_ids, self.images = list(images.keys()), list(images.values())

        self.tfms = T.Compose([
            T.Resize(256),
            T.ToTensor(),
            T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])

    def __getitem__(self, idx: int) -> dict:
        if isinstance(self.images[idx], str):
            image = Image.open(self.images[idx]).convert('RGB')
        else:
            image = Image.fromarray(self.images[idx].copy()).convert('RGB')

        return {
            'image_raw': T.functional.to_tensor(image.copy()),
            'image': self.tfms(image),
            'image_id': self.image_ids[idx]
        }

    def __len__(self) -> int:
        return len(self.images)


class InferenceDatasetCalibration(Dataset):

    def __init__(
        self,
        keypoints_raw: list[dict],
        object3d: Abstract3dModel,
        lines_num_points: int,
        circles_num_points: int,
        image_width: int,
        image_height: int,
        split_circle_central: bool = True
    ):
        super().__init__()

        self.keypoints_raw = keypoints_raw
        self.object3d = object3d
        self.lines_num_points = lines_num_points
        self.circles_num_points = circles_num_points
        self.image_width = image_width
        self.image_height = image_height
        self.split_circle_central = split_circle_central

    def __getitem__(self, idx: int) -> dict:
        keypoints_dict = self.keypoints_raw[idx]

        if self.split_circle_central:
            keypoints_dict = split_circle_central(keypoints_dict)

        # Add empty entries for non-visible segments
        for l in self.object3d.segment_names:
            if l not in keypoints_dict:
                keypoints_dict[l] = []

        per_sample_output = self.prepare_per_sample(
            keypoints_dict,
            self.object3d,
            self.lines_num_points,
            self.circles_num_points,
            self.image_width,
            self.image_height
        )

        for k in per_sample_output.keys():
            per_sample_output[k] = per_sample_output[k].unsqueeze(0)

        return per_sample_output

    def __len__(self) -> int:
        return len(self.keypoints_raw)

    @staticmethod
    def prepare_per_sample(
        keypoints_raw: dict,
        object3d: Abstract3dModel,
        lines_num_points: int,
        circles_num_points: int,
        image_width: int,
        image_height: int,
        pad_pixel_xy: float = 0.0
    ):
        r = {}
        pixel_stacked = {}

        for label, points in keypoints_raw.items():
            num_points = circles_num_points if 'Circle' in label else lines_num_points

            # If not enough points, random sample without replacement
            if num_points < len(points):
                points = random.sample(points, k=num_points)

            if len(points) > 0:
                xx = torch.tensor([a['x'] for a in points])
                yy = torch.tensor([a['y'] for a in points])
                pixel_stacked[label] = torch.stack([xx, yy], dim=-1)  # (?, 2)

                # Scale pixel annotations from [0, 1] range to source image resolution,
                # as this ranges from [1, {image_height, image_width}] shift pixel one left
                pixel_stacked[label][:, 0] = pixel_stacked[label][:, 0] * (image_width - 1)
                pixel_stacked[label][:, 1] = pixel_stacked[label][:, 1] * (image_height - 1)

        for segment_type, num_segments, segment_names in [
            ('lines', object3d.line_segments.shape[1], object3d.line_segments_names),
            ('circles', object3d.circle_segments.shape[1], object3d.circle_segments_names)
        ]:
            num_points = circles_num_points if segment_type == 'circles' else lines_num_points
            px_projected_selection = (
                torch.zeros((num_segments, num_points, 2)) + pad_pixel_xy
            )

            for segment_index, label in enumerate(segment_names):
                if label in pixel_stacked:
                    # Set annotations to first positions
                    px_projected_selection[segment_index, :pixel_stacked[label].shape[0], :] = pixel_stacked[label]

            randperm = torch.randperm(num_points)
            px_projected_selection_shuffled = px_projected_selection.clone()
            px_projected_selection_shuffled[:, :, 0] = px_projected_selection_shuffled[:, randperm, 0]
            px_projected_selection_shuffled[:, :, 1] = px_projected_selection_shuffled[:, randperm, 1]

            is_keypoint_mask = (
                (
                    0 <= px_projected_selection_shuffled[:, :, 0]
                ) & (
                    px_projected_selection_shuffled[:, :, 0] < image_width
                ) & (
                    0 < px_projected_selection_shuffled[:, :, 1]
                ) & (
                    px_projected_selection_shuffled[:, :, 1] < image_height
                )
            )

            r[f'{segment_type}__is_keypoint_mask'] = is_keypoint_mask.unsqueeze(0)

            # Reshape from (num_segments, num_points, 2) to (3, num_segments, num_points)
            px_projected_selection_shuffled = (
                kornia.geometry.conversions.convert_points_to_homogeneous(
                    px_projected_selection_shuffled
                )
            )
            px_projected_selection_shuffled = px_projected_selection_shuffled.view(
                num_segments * num_points, 3
            )
            px_projected_selection_shuffled = px_projected_selection_shuffled.transpose(0, 1)
            px_projected_selection_shuffled = px_projected_selection_shuffled.view(
                3, num_segments, num_points
            )

            r[f'{segment_type}__px_projected_selection_shuffled'] = px_projected_selection_shuffled

            ndc_projected_selection_shuffled = px_projected_selection_shuffled.clone()
            ndc_projected_selection_shuffled[0] = (
                ndc_projected_selection_shuffled[0] / image_width
            )
            ndc_projected_selection_shuffled[1] = (
                ndc_projected_selection_shuffled[1] / image_height
            )
            ndc_projected_selection_shuffled[1] = ndc_projected_selection_shuffled[1] * 2.0 - 1
            ndc_projected_selection_shuffled[0] = ndc_projected_selection_shuffled[0] * 2.0 - 1

            r[f'{segment_type}__ndc_projected_selection_shuffled'] = ndc_projected_selection_shuffled

        return r
