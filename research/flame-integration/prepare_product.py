"""Apply all product edits to a dedicated, pinned PixelOS checkout in one operation."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = {
    "device/google/coral": ("938cd7d973142fa13514e3b763a2c1bb7267bbfd", "flame-drm.patch"),
    "vendor/google/flame": ("8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4", "flame-vendor-drm.patch"),
    "external/minigbm": ("ce79bbee67b3e2ea7abb110e1415e9ceceaa6471", "flame-scanout.patch"),
    "system/memory/libion": ("abd899da1a42064c66067bc84f427bf27edd81f9", "flame-ion.patch"),
}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stage_tests(dst, glslc):
    for module in ("gpu", "keystore"):
        shutil.copytree(HERE/module, dst/module,
                        ignore=shutil.ignore_patterns("__pycache__", "*.class", "grid_*.h"))
    for stage in ("vert","frag"):
        subprocess.run([str(glslc), "--target-env=vulkan1.0", "-mfmt=c",
                        "grid."+stage, "-o", "grid_"+stage+".h"], cwd=dst/"gpu", check=True)
        header = (dst/"gpu"/("grid_"+stage+".h")).read_text()
        require("0x07230203" in header, "invalid SPIR-V header")


def prepare(top, glslc, sources=SOURCES):
    dest = top/"external/flame_integration_tests"
    require((top/"build/envsetup.sh").is_file(), "missing Android source root")
    require(not dest.is_symlink() and not dest.exists(), "test destination occupied")
    plan = []
    for path,(rev,name) in sources.items():
        repo = top/path
        require(Path(git(repo,"rev-parse","--show-toplevel")).resolve()==repo.resolve(), path)
        require(git(repo,"rev-parse","HEAD")==rev, "unexpected revision in "+path)
        require(not git(repo,"status","--porcelain","--untracked-files=normal"), "dirty tree "+path)
        patch = HERE/name
        git(repo,"apply","--check",str(patch))
        plan.append((repo,patch))
    # Build all generated inputs before editing any Git checkout.
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        stage = Path(scratch)/"tests"
        stage_tests(stage,glslc)
        applied = []
        try:
            for repo,patch in plan:
                git(repo,"apply",str(patch))
                applied.append((repo,patch))
                git(repo,"apply","--reverse","--check",str(patch))
            stage.rename(dest)
        except BaseException:
            for repo,patch in reversed(applied):
                git(repo,"apply","--reverse",str(patch))
            raise
    print("Flame product sources prepared. Test modules are explicit build targets only.")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("top",type=Path)
    parser.add_argument("glslc",type=Path)
    args = parser.parse_args()
    prepare(args.top.resolve(),args.glslc.resolve())
