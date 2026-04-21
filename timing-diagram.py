import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import math
class TimingDiagramEditor(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Timing Diagram Editor")
        self.geometry("1200x760")
        self.minsize(900, 540)

        self.num_lanes = 5
        self.lane_names = [f"Lane {i}" for i in range(1, self.num_lanes + 1)]
        self.colors = ["#ef476f", "#3d5afe", "#e9b949", "#2d3748", "#4aa89f"]

        self.left_margin = 110
        self.right_margin = 30
        self.top_margin = 30
        self.bottom_margin = 30
        self.lane_height = 120
        self.low_offset = 82
        self.high_offset = 28
        self.snap = 20
        self.edge_slope = 18  # horizontal run used to draw sloped transitions
        self.meta_fill = "#9aa0a6"
        self.meta_stipple = "gray25"

        # Each lane stores x positions of transitions. Signal starts low and alternates.
        default_edges = [240, 440, 640, 840, 1040]
        self.lanes = [default_edges[:] for _ in range(self.num_lanes)]
        self.meta_regions = [[] for _ in range(self.num_lanes)]  # list of (start_x, end_x) per lane

        self.selected = None  # ("edge", lane_index, edge_index) or ("meta", lane_index, region_index)
        self.dragging = False
        self.drag_start_x = 0

        self.show_grid = tk.BooleanVar(value=True)
        self.meta_start = None  # (lane_index, x)

        self._build_ui()
        self._bind_events()
        self.redraw()

    def _build_ui(self):
        root = ttk.Frame(self, padding=8)
        root.pack(fill="both", expand=True)

        controls = ttk.Frame(root)
        controls.pack(fill="x", pady=(0, 8))

        ttk.Button(controls, text="Add Lane", command=self.add_lane).pack(side="left")
        ttk.Button(controls, text="Remove Lane", command=self.remove_lane).pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="Clear Selected Lane", command=self.clear_selected_lane).pack(side="left", padx=(16, 0))
        ttk.Button(controls, text="Clear Metastability", command=self.clear_selected_lane_metastability).pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="Reset Example", command=self.reset_example).pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="Rename Lane", command=self.rename_selected_lane).pack(side="left", padx=(16, 0))
        ttk.Button(controls, text="Save Image", command=self.save_image).pack(side="left", padx=(6, 0))
        ttk.Checkbutton(controls, text="Show grid", variable=self.show_grid, command=self.redraw).pack(side="left", padx=(16, 0))

        help_text = (
            "Left click near an edge handle to drag it left/right.  "
            "Right click inside a lane to insert an edge.  "
            "Delete removes the selected edge or metastable region.  "
            "Right-click adds an edge. Shift+right-click marks a metastable shaded region.  "
            "Use Rename Lane to rename the selected lane, then Save Image to export a PNG."
        )
        ttk.Label(root, text=help_text).pack(anchor="w", pady=(0, 8))

        self.canvas = tk.Canvas(root, bg="#efefef", highlightthickness=1, highlightbackground="#9a9a9a")
        self.canvas.pack(fill="both", expand=True)

        status = ttk.Frame(root)
        status.pack(fill="x", pady=(8, 0))
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(status, textvariable=self.status_var).pack(side="left")

    def _bind_events(self):
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self.on_left_down)
        self.canvas.bind("<Double-Button-1>", self.on_double_click)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_up)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<Shift-Button-3>", self.on_shift_right_click)

        self.bind("<Delete>", self.delete_selected)
        self.bind("<BackSpace>", self.delete_selected)
        self.bind("<Escape>", self.clear_selection)

    # ---------- Geometry helpers ----------

    def diagram_width(self):
        return max(self.canvas.winfo_width() - self.right_margin, self.left_margin + 200)

    def lane_top(self, lane_index):
        return self.top_margin + lane_index * self.lane_height

    def lane_bottom(self, lane_index):
        return self.lane_top(lane_index) + self.lane_height

    def lane_y(self, lane_index, high):
        base = self.lane_top(lane_index)
        return base + (self.high_offset if high else self.low_offset)

    def lane_from_y(self, y):
        for i in range(self.num_lanes):
            if self.lane_top(i) <= y <= self.lane_bottom(i):
                return i
        return None

    def snap_x(self, x):
        x = max(self.left_margin + self.snap, min(self.diagram_width() - self.snap, x))
        return round(x / self.snap) * self.snap

    # ---------- Drawing ----------

    def redraw(self):
        self.canvas.delete("all")
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()

        if self.show_grid.get():
            x0 = self.left_margin
            x1 = width - self.right_margin
            y0 = self.top_margin
            y1 = min(height - self.bottom_margin, self.top_margin + self.num_lanes * self.lane_height)
            for x in range(int(x0), int(x1) + 1, self.snap):
                self.canvas.create_line(x, y0, x, y1, fill="#dddddd")

        for i in range(self.num_lanes):
            top = self.lane_top(i)
            bottom = self.lane_bottom(i)

            self.canvas.create_rectangle(
                0, top, width, bottom,
                outline="#222222", width=2, fill=""
            )
            self.canvas.create_text(
                60, (top + bottom) / 2, text=self.lane_names[i],
                font=("Times New Roman", 14), fill="#444444", anchor="w"
            )

            self.draw_lane_signal(i)

    def draw_lane_signal(self, lane_index):
        edges = self.lanes[lane_index]
        color = self.colors[lane_index % len(self.colors)]
        start_x = self.left_margin + self.snap
        end_x = self.diagram_width() - self.snap
        low_y = self.lane_y(lane_index, high=False)
        high_y = self.lane_y(lane_index, high=True)

        # Draw metastable regions first: both high and low shown simultaneously with shaded area.
        for region_index, (mx1, mx2) in enumerate(self.meta_regions[lane_index]):
            selected = self.selected == ("meta", lane_index, region_index)
            self.canvas.create_rectangle(
                mx1, high_y, mx2, low_y,
                fill=self.meta_fill,
                outline=color if selected else "",
                width=2 if selected else 0,
                stipple=self.meta_stipple,
            )
            self.canvas.create_line(mx1, high_y, mx2, high_y, fill=color, width=2.0)
            self.canvas.create_line(mx1, low_y, mx2, low_y, fill=color, width=2.0)

            handle_w = 5 if selected else 4
            y_mid = (high_y + low_y) / 2
            for hx in (mx1, mx2):
                self.canvas.create_rectangle(
                    hx - handle_w, y_mid - handle_w,
                    hx + handle_w, y_mid + handle_w,
                    fill="#ffffff" if selected else color,
                    outline=color,
                    width=2 if selected else 1,
                )

        # Build polyline points. Signal starts low and toggles at every edge.
        # Each edge is drawn with a short diagonal segment instead of a vertical rise/fall.
        pts = []
        state_high = False
        current_y = low_y
        pts.extend([start_x, current_y])

        half_slope = self.edge_slope / 2

        for x in edges:
            x1 = max(start_x, x - half_slope)
            x2 = min(end_x, x + half_slope)

            pts.extend([x1, current_y])  # horizontal before edge

            state_high = not state_high
            next_y = high_y if state_high else low_y
            pts.extend([x2, next_y])     # sloped transition

            current_y = next_y

        pts.extend([end_x, current_y])
        self.canvas.create_line(*pts, fill=color, width=2.2, smooth=False)

        # Edge handles
        for idx, x in enumerate(edges):
            selected = self.selected == ("edge", lane_index, idx)
            y_mid = (low_y + high_y) / 2
            r = 6 if selected else 4
            self.canvas.create_oval(
                x - r, y_mid - r, x + r, y_mid + r,
                fill="#ffffff" if selected else color,
                outline=color,
                width=2 if selected else 1,
            )

        # In-progress metastability placement preview
        if self.meta_start is not None and self.meta_start[0] == lane_index:
            mx1 = self.meta_start[1]
            y_mid = (high_y + low_y) / 2
            self.canvas.create_line(mx1, high_y, mx1, low_y, fill=color, dash=(3, 3))
            self.canvas.create_text(mx1 + 8, y_mid, text="metastability start", anchor="w", fill="#444444")

    # ---------- Interaction ----------

    def nearest_edge(self, x, y, max_dist=10):
        best = None
        best_dist = float("inf")
        for lane_index, edges in enumerate(self.lanes):
            low_y = self.lane_y(lane_index, high=False)
            high_y = self.lane_y(lane_index, high=True)
            y_mid = (low_y + high_y) / 2
            for edge_index, ex in enumerate(edges):
                d = math.hypot(x - ex, y - y_mid)
                if d <= max_dist and d < best_dist:
                    best = ("edge", lane_index, edge_index)
                    best_dist = d
        return best

    def nearest_meta_region(self, x, y):
        lane_index = self.lane_from_y(y)
        if lane_index is None:
            return None
        for region_index, (x1, x2) in enumerate(self.meta_regions[lane_index]):
            if x1 <= x <= x2:
                return ("meta", lane_index, region_index)
        return None

    def on_left_down(self, event):
        hit = self.nearest_edge(event.x, event.y, max_dist=12)
        if hit is None:
            hit = self.nearest_meta_region(event.x, event.y)

        if hit is not None:
            self.selected = hit
            self.dragging = True
            self.drag_start_x = event.x
            if hit[0] == "edge":
                self.status_var.set(f"Selected {self.lane_names[hit[1]]}, edge {hit[2] + 1}")
            else:
                x1, x2 = self.meta_regions[hit[1]][hit[2]]
                self.status_var.set(f"Selected metastability in {self.lane_names[hit[1]]}: {x1} to {x2}")
        else:
            lane_index = self.lane_from_y(event.y)
            if lane_index is not None:
                self.selected = ("lane", lane_index, -1)
                self.status_var.set(f"Selected {self.lane_names[lane_index]}")
            else:
                self.selected = None
                self.status_var.set("No edge selected")
        self.redraw()

    def on_left_drag(self, event):
        if not self.dragging or self.selected is None:
            return

        kind, lane_index, item_index = self.selected

        if kind == "edge":
            edges = self.lanes[lane_index]
            new_x = self.snap_x(event.x)

            min_gap = self.snap
            left_bound = self.left_margin + self.snap
            right_bound = self.diagram_width() - self.snap

            if item_index > 0:
                left_bound = edges[item_index - 1] + min_gap
            if item_index < len(edges) - 1:
                right_bound = edges[item_index + 1] - min_gap

            new_x = max(left_bound, min(right_bound, new_x))
            edges[item_index] = new_x
            self.status_var.set(f"Dragging {self.lane_names[lane_index]}, edge {item_index + 1}: x={new_x}")

        elif kind == "meta":
            regions = self.meta_regions[lane_index]
            x1, x2 = regions[item_index]
            width = x2 - x1
            new_x1 = self.snap_x(event.x - width / 2)
            new_x2 = new_x1 + width

            left_bound = self.left_margin + self.snap
            right_bound = self.diagram_width() - self.snap
            if new_x1 < left_bound:
                new_x1 = left_bound
                new_x2 = new_x1 + width
            if new_x2 > right_bound:
                new_x2 = right_bound
                new_x1 = new_x2 - width

            regions[item_index] = (new_x1, new_x2)
            self.status_var.set(f"Dragging metastability in {self.lane_names[lane_index]}: {new_x1} to {new_x2}")

        self.redraw()

    def on_left_up(self, event):
        self.dragging = False

    def on_right_click(self, event):
        lane_index = self.lane_from_y(event.y)
        if lane_index is None:
            return

        if self.meta_start is not None:
            self.meta_start = None

        new_x = self.snap_x(event.x)
        edges = self.lanes[lane_index][:]

        # Insert only if not too close to an existing edge.
        for ex in edges:
            if abs(ex - new_x) < self.snap:
                self.status_var.set("Too close to an existing edge")
                return

        edges.append(new_x)
        edges.sort()
        self.lanes[lane_index] = edges
        edge_index = edges.index(new_x)
        self.selected = ("edge", lane_index, edge_index)
        self.status_var.set(f"Inserted edge in {self.lane_names[lane_index]} at x={new_x}")
        self.redraw()

    def on_shift_right_click(self, event):
        lane_index = self.lane_from_y(event.y)
        if lane_index is None:
            return

        new_x = self.snap_x(event.x)

        if self.meta_start is None:
            self.meta_start = (lane_index, new_x)
            self.selected = ("lane", lane_index, -1)
            self.status_var.set(f"Metastability start set in {self.lane_names[lane_index]} at x={new_x}. Shift+right-click again to finish.")
            self.redraw()
            return

        start_lane, start_x = self.meta_start
        if start_lane != lane_index:
            self.status_var.set("Finish metastability region in the same lane where you started it.")
            return

        x1, x2 = sorted((start_x, new_x))
        if x2 - x1 < self.snap:
            self.status_var.set("Metastability region is too narrow.")
            return

        self.meta_regions[lane_index].append((x1, x2))
        self.meta_regions[lane_index].sort()
        region_index = self.meta_regions[lane_index].index((x1, x2))
        self.selected = ("meta", lane_index, region_index)
        self.meta_start = None
        self.status_var.set(f"Added metastability in {self.lane_names[lane_index]}: {x1} to {x2}")
        self.redraw()

    def delete_selected(self, event=None):
        if self.selected is None:
            return
        kind, lane_index, item_index = self.selected
        if kind == "edge":
            if 0 <= item_index < len(self.lanes[lane_index]):
                del self.lanes[lane_index][item_index]
                self.status_var.set(f"Deleted edge {item_index + 1} from {self.lane_names[lane_index]}")
        elif kind == "meta":
            if 0 <= item_index < len(self.meta_regions[lane_index]):
                del self.meta_regions[lane_index][item_index]
                self.status_var.set(f"Deleted metastability from {self.lane_names[lane_index]}")
        self.selected = None
        self.redraw()

    def clear_selection(self, event=None):
        self.selected = None
        self.dragging = False
        self.status_var.set("Selection cleared")
        self.redraw()


    def on_double_click(self, event):
        lane_index = self.lane_from_y(event.y)
        if lane_index is None:
            return
        self.selected = (lane_index, -1)
        self.rename_selected_lane()

    def get_selected_lane_index(self):
        if self.selected is not None:
            return self.selected[1]
        return 0

    def rename_selected_lane(self):
        lane_index = self.get_selected_lane_index()
        current_name = self.lane_names[lane_index]
        new_name = simpledialog.askstring("Rename Lane", "Lane name:", initialvalue=current_name, parent=self)
        if new_name is None:
            return
        new_name = new_name.strip()
        if not new_name:
            messagebox.showwarning("Rename Lane", "Lane name cannot be empty.")
            return
        self.lane_names[lane_index] = new_name
        self.status_var.set(f"Renamed lane to {new_name}")
        self.redraw()

    def save_image(self):
        file_path = filedialog.asksaveasfilename(
            title="Save timing diagram",
            defaultextension=".png",
            filetypes=[("PNG image", "*.png")]
        )
        if not file_path:
            return

        self.update_idletasks()

        try:
            from PIL import ImageGrab

            # Get absolute position of canvas on screen
            x = self.canvas.winfo_rootx()
            y = self.canvas.winfo_rooty()
            w = self.canvas.winfo_width()
            h = self.canvas.winfo_height()

            img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
            img.save(file_path)
            self.status_var.set(f"Saved image to {file_path}")

        except Exception as e:
            messagebox.showerror(
                "Save Image",
                "Screenshot export failed.\n"
                "Make sure Pillow is installed: pip install pillow\n\n"
                f"Details: {e}"
            )

    # ---------- Lane controls ----------

    def add_lane(self):
        self.num_lanes += 1
        self.lane_names.append(f"Lane {self.num_lanes}")
        self.lanes.append([240, 440, 640, 840, 1040])
        self.meta_regions.append([])
        self.status_var.set(f"Added Lane {self.num_lanes}")
        self.redraw()

    def remove_lane(self):
        if self.num_lanes <= 1:
            return
        removed = self.lane_names.pop()
        self.lanes.pop()
        self.meta_regions.pop()
        self.num_lanes -= 1
        if self.selected and self.selected[0] >= self.num_lanes:
            self.selected = None
        self.status_var.set(f"Removed {removed}")
        self.redraw()

    def clear_selected_lane_metastability(self):
        lane_index = self.get_selected_lane_index()
        self.meta_regions[lane_index] = []
        if self.selected is not None and self.selected[1] == lane_index and self.selected[0] == "meta":
            self.selected = None
        self.meta_start = None
        self.status_var.set(f"Cleared metastability for {self.lane_names[lane_index]}")
        self.redraw()

    def clear_selected_lane(self):
        lane_index = self.get_selected_lane_index()
        self.lanes[lane_index] = []
        self.meta_regions[lane_index] = []
        self.selected = None
        self.status_var.set(f"Cleared {self.lane_names[lane_index]}")
        self.redraw()

    def reset_example(self):
        default_edges = [240, 440, 640, 840, 1040]
        self.num_lanes = 5
        self.lane_names = [f"Lane {i}" for i in range(1, self.num_lanes + 1)]
        self.lanes = [default_edges[:] for _ in range(self.num_lanes)]
        self.meta_regions = [[] for _ in range(self.num_lanes)]
        self.meta_start = None
        self.selected = None
        self.status_var.set("Reset to example")
        self.redraw()


if __name__ == "__main__":
    app = TimingDiagramEditor()
    app.mainloop()
