import configparser
import tempfile
import unittest
from pathlib import Path

import catalog
from storage import BASELINE


def parse(raw):
    setup = configparser.ConfigParser(interpolation=None)
    setup.read_string(raw.decode('utf-8-sig'))
    return {k: dict(setup[k]) for k in setup.sections()}


class CatalogTests(unittest.TestCase):
    def test_personal_catalog_is_relative_to_the_selected_file(self):
        selected = catalog.render_setup(BASELINE, {'WING_1': 17, 'WING_2': 19, 'FINAL_RATIO': 4})
        pool = catalog.build_personal_catalog(selected)
        base = pool[0]
        self.assertEqual(base['label'], 'Normal setup')
        self.assertFalse(base['changes'])
        self.assertEqual(base['features']['wing_front'], 17)
        self.assertEqual(base['features']['wing_rear'], 19)
        self.assertEqual(len(pool), len({c['id'] for c in pool}))
        allowed = set(catalog.GEAR_KEYS) | {'WING_1', 'WING_2', 'FINAL_RATIO'}
        source = parse(selected)
        for candidate in pool:
            self.assertTrue(set(candidate['changes']) <= allowed)
            f = candidate['features']
            self.assertAlmostEqual(f['gear_1_ratio'] * f['final_drive_ratio'],
                                   base['features']['gear_1_ratio'] * base['features']['final_drive_ratio'], places=3)
            result = parse(catalog.render_setup(selected, candidate['changes']))
            for key in source.keys() - candidate['changes'].keys():
                self.assertEqual(result[key], source[key])

    def test_file_labeled_for_another_car_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Lotus Exos'):
            catalog.build_personal_catalog(BASELINE.read_bytes() + b'\n[CAR]\nMODEL=lotus_49\n')

    def test_reproducible_legal_setups_keep_untuned_settings(self):
        base = parse(BASELINE.read_bytes())
        entries = catalog.build_catalog(BASELINE)
        self.assertEqual(entries, catalog.build_catalog(BASELINE, 'some/other/garage'))
        self.assertEqual(entries[0]['id'], 'baseline')
        self.assertEqual(len(entries), len({e['id'] for e in entries}))
        self.assertGreater(len(entries), 100)
        for candidate in entries:
            with self.subTest(candidate=candidate['id']):
                expected = base.copy()
                for key, value in candidate['changes'].items():
                    self.assertIn(value, catalog.LIMITS[key])
                    expected[key] = {'value': str(value)}
                actual = parse(catalog.render_setup(BASELINE, candidate['changes']))
                self.assertEqual(actual, expected)
                gears = [candidate['features'][f'gear_{i}_ratio'] for i in range(1, 7)]
                self.assertTrue(all(a > b for a, b in zip(gears, gears[1:])))

    def test_render_byte_preservation_and_invalid_values(self):
        original = b'\xef\xbb\xbf[WING_1]\r\n  Value = +12  ; \xe9\r\n[WING_2]\nVALUE=12'
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'example.ini'
            p.write_bytes(original)
            self.assertEqual(catalog.render_setup(p, {}), original)
            self.assertEqual(catalog.render_setup(p, {'WING_1': 12}), original)
            self.assertEqual(catalog.render_setup(p, {'WING_1': 6}), original.replace(b'+12', b'6'))
            for changes in ({'WING_1': 31}, {'DIFF_POWER': 12}, {'WING_1': True}, {'FUEL': 1}, {'FINAL_RATIO': 0}):
                with self.assertRaises(ValueError):
                    catalog.render_setup(p, changes)
            p.write_bytes(original + b'\nVALUE=2')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                catalog.render_setup(p, {'WING_2': 3})


if __name__ == '__main__':
    unittest.main()
