def mount_alternate(app, service):
    from nicegui import ui

    @ui.page("/")
    async def overview():
        ui.label("Review operations").classes("text-2xl")
        rows = await service().list()
        ui.table(
            columns=[{"name": column, "label": column.title(), "field": column}
                     for column in ("id", "role", "status")],
            rows=[{column: row[column] for column in ("id", "role", "status")} for row in rows],
            row_key="id",
        )

    ui.run_with(app, mount_path="/alternate", title="Review operations")
