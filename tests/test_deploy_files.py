"""Tests de los ficheros de despliegue (`Dockerfile`, `supervisord.conf`, `init.sh` y `.dockerignore`)."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    """Devuelve el texto de un fichero del repositorio."""
    return (ROOT / path).read_text()


def test_dockerfile_bakes_the_commit():
    """La imagen lleva el commit como variable de entorno (no hay `.git` dentro)."""
    dockerfile = read('Dockerfile')
    assert 'ARG GIT_COMMIT=' in dockerfile and 'ENV GIT_COMMIT=${GIT_COMMIT}' in dockerfile


def test_dockerignore_keeps_credentials_and_git_history_out_of_the_image():
    """Docker ancla los patrones en la raíz del contexto: `*.env` solo no cubre `deploy/*.env`."""
    patterns = read('.dockerignore').splitlines()
    for pattern in ('.git', '**/*.env', '**/env.*', '**/*.key', '**/*.crt', '**/*.pem'):
        assert pattern in patterns


def test_supervisord_and_init_take_the_workers_from_the_environment():
    """gunicorn toma los workers de GUNICORN_WORKERS y init.sh lo exporta con 4 por defecto."""
    conf = read('deploy/docker/supervisord.conf')
    init = read('deploy/docker/init.sh')
    assert '-w %(ENV_GUNICORN_WORKERS)s' in conf and '/proc/1/fd/1' in conf
    assert 'GUNICORN_WORKERS="${GUNICORN_WORKERS:-4}"' in init
    assert subprocess.run(['bash', '-n', 'deploy/docker/init.sh'], cwd=ROOT).returncode == 0


def fake_python(tmp_path, code=0):
    """Un `python` falso en el PATH que anota sus argumentos y termina con `code`."""
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    script = bin_dir / 'python'
    script.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "{}"\nexit {}\n'.format(tmp_path / 'args', code))
    script.chmod(0o755)
    return bin_dir


def run_init(tmp_path, env):
    """Ejecuta `init.sh` con el `python` falso delante en el PATH y solo las variables dadas."""
    bin_dir = fake_python(tmp_path, code=3)
    full = {'PATH': '{}:{}'.format(bin_dir, os.environ['PATH']), **env}
    return subprocess.run(['bash', 'deploy/docker/init.sh'], cwd=ROOT, env=full, capture_output=True, text=True)


def test_init_execs_the_job_with_the_json_as_one_argument_and_returns_its_exit_code(tmp_path):
    """El nombre del job es la primera palabra, el resto un solo argumento (JSON con espacios) y el contenedor
    termina con el código de salida del job."""
    init = read('deploy/docker/init.sh')
    assert 'exec python /app/job.py "$job_name" ${job_params:+"$job_params"}' in init
    done = run_init(tmp_path, {'RUN_JOB': 'test {"msg":"hola mundo","tags":["a b","c"]}'})
    assert done.returncode == 3
    assert (tmp_path / 'args').read_text().splitlines() == ['/app/job.py', 'test', '{"msg":"hola mundo","tags":["a b","c"]}']


def test_init_refuses_an_idle_container(tmp_path):
    """Sin `RUN_JOB` ni servicios el contenedor termina con 1 en vez de quedarse ocioso."""
    done = run_init(tmp_path, {})
    assert done.returncode == 1 and 'Nothing to run' in done.stderr
    assert subprocess.run(['bash', '-n', 'deploy/docker/init.sh'], cwd=ROOT).returncode == 0
