"""One local control panel for an active preview or a device-free rehearsal."""

from importlib.resources import files

from factoryvision.app import language
from factoryvision.app.localized import st

_center = st.components.v2.component(
    "camera_center",
    html='<div class="fv-camera-center"></div>',
    js=files("factoryvision.app").joinpath("camera_center.mjs").read_text(encoding="utf-8"),
    isolate_styles=False,
)


def live(generation):
    """The native camera and its independent signal guard must share this container."""
    _center(
        key=f"camera_center_{generation}",
        data={"greek": language.greek(), "simulation": False},
    )


def rehearsal():
    with st.expander("Camera Control Center · simulation"):
        st.caption(
            "Practise changing and restoring settings without a camera. "
            "Each scenario starts a new simulated preview."
        )
        _center(
            key="camera_center_rehearsal",
            data={"greek": language.greek(), "simulation": True},
        )
