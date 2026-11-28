import unittest
import stl_engine


class TestSnapSTLEngine(unittest.TestCase):
    def test_all_four_models_are_100pct_watertight_manifold(self):
        cases = [
            ("gridfinity", {"gx": 2, "gy": 1, "height": 35, "div_x": 3, "div_y": 1, "magnets": 1}),
            ("desiccant", {"length": 82, "width": 44, "height": 50, "wall": 2.2, "slot_w": 1.8}),
            ("cable_comb", {"desk_thickness": 25, "slots": 5, "cable_dia": 5.5}),
            ("vertical_stand", {"device_thickness": 16.5, "stand_length": 120, "base_width": 78, "wall_height": 52}),
            ("skadis_bin", {"length": 90, "width": 55, "height": 60, "wall": 2.4}),
            ("battery_tray", {"cell_dia": 15.0, "cols": 4, "rows": 2, "depth": 28}),
            ("mac_mini_m4", {"body_width": 128.0, "body_height": 51.0, "depth": 112.0, "wall": 4.0, "ssd_pocket": 1, "ssd_width": 54.0, "ssd_thickness": 18.5}),
            ("mac_mini_m4", {"body_width": 128.0, "body_height": 51.0, "depth": 112.0, "wall": 4.0, "ssd_pocket": 0}),
            ("ssd_dock", {"ssd_width": 54.0, "ssd_thickness": 18.5, "desk_thickness": 25.0, "dock_length": 86.0}),
        ]
        for model_type, params in cases:
            with self.subTest(model_type=model_type):
                tris, meta = stl_engine.build_model(model_type, params)
                ok, stats = stl_engine.check_watertight_manifold(tris)
                self.assertTrue(ok, f"{model_type} failed manifold check: {stats}")
                vol_cm3 = stl_engine.estimate_volume_cm3(tris)
                self.assertGreater(vol_cm3, 2.0)
                stl_bytes = stl_engine.write_binary_stl(tris)
                self.assertEqual(len(stl_bytes), 84 + 50 * len(tris))
                prev = stl_engine.triangles_to_preview_json(tris)
                self.assertEqual(prev["triangles"], len(tris))
                self.assertTrue(meta["name"].endswith(".stl"))


if __name__ == "__main__":
    unittest.main()
