import csv, hashlib, sqlite3, sys, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build_candidates as builder
from map_helpers import selected_candidate_id, selected_feature_id
sys.path.insert(0,str(builder.EXP/"candidate_review_v1"/"src"))
import review_system

class CandidatePointTests(unittest.TestCase):
    def test_polygon_centroid_and_point_containment(self):
        rings=[[(0,0),(2,0),(2,2),(0,2),(0,0)]]
        self.assertEqual(builder.polygon_centroid(rings),(1.0,1.0))
        self.assertTrue(builder._ring_contains(rings[0],1,1))
        self.assertFalse(builder._ring_contains(rings[0],3,1))

    def test_existing_candidate_ids_and_coordinates_are_filtered_to_state(self):
        rows,excluded=builder.build_rows()
        self.assertEqual(len(rows),386)
        self.assertEqual(len(excluded),258)
        self.assertEqual(len({r['candidate_id'] for r in rows}),386)
        self.assertEqual(len({r['candidate_id'] for r in excluded}),258)
        self.assertEqual(len({r['candidate_id'] for r in rows}),386)
        self.assertTrue(all(-90<=float(r['latitude'])<=90 and -180<=float(r['longitude'])<=180 for r in rows))
        self.assertTrue(all(r['coordinate_reference_system']=='EPSG:4326' for r in rows))
        self.assertTrue(all(r['valid_observation_count']=='' for r in rows))
        self.assertTrue(all('unverified' in r['predicted_class'] for r in rows))
        inside=[r for r in rows if r['study_area_status']=='inside_state']
        outside=[r for r in rows if r['study_area_status']!='inside_state']
        self.assertEqual(len(inside),128);self.assertEqual(len(outside),258)
        self.assertTrue(all(builder._in_state(float(r['longitude']),float(r['latitude'])) for r in inside))

    def test_csv_export_is_complete_and_refuses_overwrite(self):
        rows,_=builder.build_rows()
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'points.csv';builder.write_csv(path,rows)
            with path.open(encoding='utf-8-sig',newline='') as f: loaded=list(csv.DictReader(f))
            self.assertEqual(len(loaded),386)
            self.assertTrue({'candidate_id','latitude','longitude','predicted_class','candidate_score','ranking','district','source_scene','acquisition_date','valid_observation_count','review_status','verification_status','study_area_status','coordinate_reference_system'}.issubset(loaded[0]))
            with self.assertRaises(FileExistsError): builder.write_csv(path,rows)

    def test_source_gpkg_and_review_database_unchanged(self):
        paths=[builder.GPKG,builder.REVIEW_DB]
        before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        rows,_=builder.build_rows();self.assertTrue(rows)
        after=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.assertEqual(before,after)

    def test_map_point_selection_resolves_existing_candidate_only(self):
        event={"selection":{"objects":{"candidate_points":[{"candidate_id":"derived_00001"}]}}}
        self.assertEqual(selected_candidate_id(event,["derived_00001"]),"derived_00001")
        self.assertIsNone(selected_candidate_id(event,["derived_00002"]))

    def test_map_polygon_selection_resolves_feature_candidate_id(self):
        event={"selection":{"objects":{"pilot_candidate_regions":[{"properties":{"candidate_id":"pilot_spectral_003"}}]}}}
        self.assertEqual(selected_feature_id(event,"pilot_candidate_regions","candidate_id",["pilot_spectral_003"]),"pilot_spectral_003")
        self.assertIsNone(selected_feature_id(event,"other_layer","candidate_id",["pilot_spectral_003"]))

    def test_review_persistence_works_on_temporary_database_copy(self):
        original=review_system.DB
        with tempfile.TemporaryDirectory() as td:
            test_db=Path(td)/"reviews.sqlite";test_db.write_bytes(original.read_bytes())
            before=hashlib.sha256(original.read_bytes()).hexdigest()
            review_system.DB=test_db
            try:
                review_system.update_review("derived_00001","Uncertain",source="offline test",date="2026-11-04",reviewer_id="test",notes="temporary database only")
            finally: review_system.DB=original
            con=sqlite3.connect(f"file:{test_db.as_posix()}?mode=ro",uri=True)
            try:
                self.assertEqual(con.execute("select review_status from candidates where candidate_id='derived_00001'").fetchone()[0],"Uncertain")
                self.assertEqual(con.execute("select count(*) from review_history where candidate_id='derived_00001'").fetchone()[0],1)
            finally:con.close()
            self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),before)

if __name__=='__main__': unittest.main()
