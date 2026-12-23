"""Exercise all patches in one temporary tree with pinned source files."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from prepare_product import SOURCES, git, prepare, require


def check(folders,compiler):
    require(len(folders)==len(SOURCES),"incomplete source set")
    with tempfile.TemporaryDirectory() as tmp:
        top=Path(tmp)
        (top/"external").mkdir()
        (top/"build").mkdir()
        (top/"build/envsetup.sh").touch()
        fixtures={}
        for (name,(_,patch)),folder in zip(SOURCES.items(), folders):
            repo=top/name
            shutil.copytree(folder,repo)
            git(repo,"init","-q")
            git(repo,"add",".")
            git(repo,"-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                "commit","-qm","Pinned subset")
            fixtures[name]=(git(repo,"rev-parse","HEAD"),patch)
        # A changed final tree must leave every earlier tree untouched.
        ion=top/"system/memory/libion/ion_legacy.c"
        orig=ion.read_bytes()
        ion.write_bytes(orig+b"\n/* fixture */")
        try:
            prepare(top,compiler,fixtures)
        except ValueError as exc:
            require("dirty tree" in str(exc),str(exc))
        else:
            raise ValueError("accepted modified libion")
        ion.write_bytes(orig)
        for name in fixtures:
            require(not git(top/name,"status","--porcelain"),name)
        prepare(top,compiler,fixtures)
        for name,(_,patch) in fixtures.items():
            git(top/name,"apply","--reverse","--check",str(Path(__file__).resolve().with_name(patch)))
        gpu=top/"external/flame_integration_tests/gpu"
        require((gpu/"android_buffer.cpp").is_file(),"missing AHB")
        require((gpu.parent/"keystore/src/HardwareKeyTest.java").is_file(),"missing Keystore test")
        # Check local make expansion only. External Android includes are outside the fixture.
        mk=['TARGET_PRODUCT := custom_flame','soong_config_set = $(eval $(1)_$(2) := $(3))',
            'soong_config_set_bool = $(eval $(1)_$(2) := $(3))']
        for f in ("device/google/coral/device-common.mk","device/google/coral/BoardConfig-common.mk",
                  "vendor/google/flame/flame-vendor.mk"):
            mk.extend(x for x in (top/f).read_text().splitlines() if not x.startswith(("include ","-include ")))
        mk.extend(['all:', '\t@echo $(minigbm_platform) $(libion_legacy_impl) $(BOARD_MESA3D_GALLIUM_DRIVERS) $(BOARD_MESA3D_VULKAN_DRIVERS)',
                   '\t@echo $(PRODUCT_PACKAGES)'])
        result=subprocess.check_output(["make","-sf","-","all"],cwd=top,text=True,input="\n".join(mk)+"\n")
        config,modules=result.strip().splitlines()[-2:]
        require(config=="msm true freedreno freedreno",config)
        names=set(modules.split())
        expected={"mapper.minigbm","vulkan.freedreno","libEGL_mesa","qseecomd","citadeld",
                  "android.hardware.keymaster@4.0-service-qti","android.hardware.keymaster@4.1-service.citadel",
                  "android.hardware.graphics.allocator-service.minigbm","com.android.hardware.graphics.composer.drm_hwcomposer"}
        require(expected<=names,str(expected-names))
        require(not names.intersection({"libEGL_adreno","vulkan.adreno","gralloc.qcom","hwcomposer.qcom",
                                        "FlameHardwareKeyTest","FlameGraphicsTest"}),"wrong product package")
        print("Combined source preparation and local Make expansion verified")


if __name__=="__main__":
    check(sys.argv[1:5],Path(sys.argv[5]).resolve())
