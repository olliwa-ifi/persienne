"""Interface Trame de la visualisation PyVista."""

from trame.app import get_server
from trame.ui.vuetify3 import SinglePageLayout
from trame.widgets import vtk as vtk_widgets
from trame.widgets import vuetify3


RENDER_MODES = [
    "Surface",
    "Surface avec arêtes",
    "Fil de fer",
]


def create_web_ui(plotter, parts):
    """
    Construit l'interface Trame et renvoie le serveur.

    Doit être appelée dans le même thread que la création du Plotter.
    """
    if not parts:
        raise ValueError("Aucune pièce à afficher.")

    server = get_server(client_type="vue3")
    state = server.state
    ctrl = server.controller

    part_names = [part["name"] for part in parts]

    state.opacity = 1.0
    state.render_mode = "Surface"
    state.render_modes = list(RENDER_MODES)
    state.part_names = part_names
    state.selected_part = part_names[0]
    state.part_info = _get_part_info(parts[0])

    view_holder = {"view": None}

    def refresh_view():
        view = view_holder["view"]
        if view is not None:
            view.update()

    def set_opacity(opacity=1.0, **_kwargs):
        opacity = float(opacity)
        for part in parts:
            part["actor"].GetProperty().SetOpacity(opacity)
        refresh_view()

    def set_render_mode(render_mode="Surface", **_kwargs):
        for part in parts:
            prop = part["actor"].GetProperty()

            if render_mode == "Fil de fer":
                prop.SetRepresentationToWireframe()
                prop.SetEdgeVisibility(False)
            else:
                prop.SetRepresentationToSurface()
                show_edges = render_mode == "Surface avec arêtes"
                prop.SetEdgeVisibility(show_edges)

                if show_edges:
                    prop.SetEdgeColor(0.2, 0.2, 0.2)

        refresh_view()

    def select_part(selected_part=None, **_kwargs):
        if selected_part not in part_names:
            return

        for part in parts:
            prop = part["actor"].GetProperty()

            if part["name"] == selected_part:
                prop.SetColor(1.0, 0.45, 0.05)
                prop.SetLineWidth(3)
            else:
                prop.SetColor(part["color"])
                prop.SetLineWidth(1)

        selected = next(
            part for part in parts if part["name"] == selected_part
        )
        state.part_info = _get_part_info(selected)
        refresh_view()

    def reset_camera():
        plotter.reset_camera()
        refresh_view()

    def set_orthographic_view(view_name):
        if view_name == "face":
            plotter.view_xz()
        elif view_name == "cote":
            plotter.view_yz()
        elif view_name == "dessus":
            plotter.view_xy()
        else:
            plotter.view_isometric()

        plotter.camera.parallel_projection = True
        plotter.reset_camera()
        refresh_view()

    def view_front():
        set_orthographic_view("face")

    def view_side():
        set_orthographic_view("cote")

    def view_top():
        set_orthographic_view("dessus")

    def view_iso():
        plotter.camera.parallel_projection = False
        plotter.view_isometric()
        plotter.reset_camera()
        refresh_view()

    state.change("opacity")(set_opacity)
    state.change("render_mode")(set_render_mode)
    state.change("selected_part")(select_part)

    ctrl.reset_camera = reset_camera
    ctrl.view_front = view_front
    ctrl.view_side = view_side
    ctrl.view_top = view_top
    ctrl.view_iso = view_iso

    with SinglePageLayout(server) as layout:
        layout.title.set_text("Persienne — inspection 3D")

        with layout.content:
            with vuetify3.VContainer(
                fluid=True,
                classes="pa-2",
                style="height: calc(100vh - 64px);",
            ):
                with vuetify3.VRow(
                    classes="ma-0",
                    style="height: 100%;",
                ):
                    # Les colonnes s'empilent sur petit écran.
                    with vuetify3.VCol(
                        cols=12,
                        md=3,
                        classes="pa-3",
                        style="overflow-y: auto;",
                    ):
                        vuetify3.VCardTitle("Contrôles")

                        vuetify3.VCardSubtitle("Vues")
                        vuetify3.VBtn(
                            "Zoom étendu",
                            click=ctrl.reset_camera,
                            block=True,
                            classes="mb-2",
                        )
                        vuetify3.VBtn(
                            "Face",
                            click=ctrl.view_front,
                            block=True,
                            classes="mb-2",
                        )
                        vuetify3.VBtn(
                            "Côté",
                            click=ctrl.view_side,
                            block=True,
                            classes="mb-2",
                        )
                        vuetify3.VBtn(
                            "Dessus",
                            click=ctrl.view_top,
                            block=True,
                            classes="mb-2",
                        )
                        vuetify3.VBtn(
                            "Isométrique",
                            click=ctrl.view_iso,
                            block=True,
                            classes="mb-4",
                        )

                        vuetify3.VDivider(classes="my-3")
                        vuetify3.VCardSubtitle("Affichage")

                        vuetify3.VSlider(
                            v_model=("opacity", 1.0),
                            min=0.1,
                            max=1.0,
                            step=0.05,
                            label="Opacité",
                            thumb_label=True,
                        )

                        vuetify3.VSelect(
                            v_model=("render_mode", "Surface"),
                            items=("render_modes", state.render_modes),
                            label="Mode de rendu",
                            variant="outlined",
                            density="comfortable",
                            classes="mt-3",
                        )

                        vuetify3.VDivider(classes="my-3")
                        vuetify3.VCardSubtitle("Inspection d'une pièce")

                        vuetify3.VSelect(
                            v_model=("selected_part", state.selected_part),
                            items=("part_names", state.part_names),
                            label="Pièce",
                            variant="outlined",
                            density="comfortable",
                        )

                        vuetify3.VTextarea(
                            v_model=("part_info", state.part_info),
                            label="Dimensions",
                            readonly=True,
                            rows=3,
                            auto_grow=True,
                            classes="mt-2",
                        )

                    with vuetify3.VCol(
                        cols=12,
                        md=9,
                        classes="pa-2",
                        style="height: 100%; min-height: 420px;",
                    ):
                        view = vtk_widgets.VtkRemoteView(
                            plotter.ren_win,
                            ref="louver_view",
                            style=(
                                "height: 100%;"
                                "min-height: 420px;"
                                "width: 100%;"
                                "display: block;"
                            ),
                        )
                        view_holder["view"] = view

    return server


def _format_measurement(value):
    return f"{float(value):.2f}"


def _get_part_info(part):
    dx, dy, dz = part["dimensions"]

    return (
        f"{part['name']}\n"
        f"Étendue X : {_format_measurement(dx)}\n"
        f"Étendue Y : {_format_measurement(dy)}\n"
        f"Étendue Z : {_format_measurement(dz)}"
    )
