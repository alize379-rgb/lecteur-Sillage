"""Crée l'environnement privé de Sillage, puis démarre le lecteur."""
import os
import platform
from pathlib import Path
import subprocess
import sys
import venv


def interpreter(env):
    return env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def local_env(root):
    """Conserve le dossier existant, même si Python a changé depuis le dernier lancement."""
    env = root / ".venv"
    if not env.exists():
        return env
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    try:
        cfg = (env / "pyvenv.cfg").read_text(encoding="utf-8").splitlines()
        if interpreter(env).is_file() and any(
                line.startswith(f"version = {version}.") for line in cfg):
            return env
    except (OSError, UnicodeError):
        pass
    return root / f".venv-{version}"


def main():
    print(f"Sillage 1.2 | Python {platform.python_version()} | {platform.machine()}", flush=True)
    if sys.version_info < (3, 10):
        print("Installe Python 3.10 ou plus récent, puis relance Sillage.")
        return 1
    root = Path(__file__).resolve().parent
    env = local_env(root)
    exe = interpreter(env)
    requirements = root / "requirements.txt"
    stamp = env / "sillage-requirements.txt"
    new_env = not exe.exists()
    if new_env:
        print("Préparation du lecteur Sillage…", flush=True)
        venv.EnvBuilder(with_pip=True).create(env)
    if new_env or not stamp.exists() or stamp.read_bytes() != requirements.read_bytes():
        print("Installation des composants dans le dossier du lecteur. Internet est nécessaire.", flush=True)
        subprocess.run([str(exe), "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", str(requirements)], check=True)
        subprocess.run([str(exe), "-c", "import sillage"], cwd=root, check=True)
        stamp.write_bytes(requirements.read_bytes())
    return subprocess.call([str(exe), str(root / "sillage.py"), *sys.argv[1:]])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError:
        print("Installation incomplète. Les lignes ci-dessus indiquent le composant en cause.")
        print("Pour un diagnostic, copie le message complet avec la version de Python.")
        sys.exit(1)
    except OSError as error:
        print(f"Impossible de démarrer Sillage. {error}")
        print("Vérifie Python, la connexion et les droits d’écriture dans le dossier extrait.")
        sys.exit(1)
