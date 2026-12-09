import re
import shutil

import pytest

from session_report.load import ExportError, load
from tests.data import SAMPLE_EXPORT


@pytest.fixture
def export_dir(tmp_path):
    shutil.copytree(SAMPLE_EXPORT, tmp_path, dirs_exist_ok=True)
    return tmp_path


def edit(path, old, new):
    path.write_text(path.read_text().replace(old, new))


def stops_with(message):
    return pytest.raises(ExportError, match=re.escape(message))


# §3: dropping a master row would silently drop a client or an authorization
def test_stops_on_a_master_data_row_with_a_blank_field(export_dir):
    edit(export_dir / "clients.csv", "CL02,C1", "CL02,")
    with stops_with("clients.csv line 3: blank home_center_id"):
        load(export_dir)


def test_stops_on_a_duplicate_master_data_id(export_dir):
    edit(export_dir / "centers.csv", "C2,Birch,South", "C1,Birch,South")
    with stops_with("centers.csv line 3: duplicate center_id C1"):
        load(export_dir)


def test_stops_on_a_master_data_id_that_points_to_nothing(export_dir):
    edit(export_dir / "authorizations.csv", "AU6,CL05", "AU6,CL77")
    with stops_with("authorizations.csv line 7: client_id CL77 is not in clients.csv"):
        load(export_dir)


# §3: a blank region would drop a center from every region's view
def test_stops_on_a_center_with_a_blank_region(export_dir):
    edit(export_dir / "centers.csv", "C2,Birch,South", "C2,Birch, ")
    with stops_with("centers.csv line 3: blank region"):
        load(export_dir)


# §3: "north " and "North" are one region, so the filter never shows half of one
def test_reads_one_spelling_per_region_whatever_its_capitals_and_spaces(export_dir):
    edit(export_dir / "centers.csv", "C1,Alder,North", "C1,Alder,NORTH  EAST ")
    edit(export_dir / "centers.csv", "C2,Birch,South", "C2,Birch, north east")
    assert load(export_dir).center_regions == {"C1": "North East", "C2": "North East"}


def test_stops_on_a_master_data_date_or_number_that_does_not_parse(export_dir):
    authorizations = export_dir / "authorizations.csv"
    edit(authorizations, "AU4,CL03,8,", "AU4,CL03,eight,")
    with stops_with("authorizations.csv line 5: authorized_hours_per_week 'eight' does not parse"):
        load(export_dir)
    edit(authorizations, "AU4,CL03,eight,", "AU4,CL03,8,")
    edit(authorizations, "AU3,CL02,10,2026-10-01", "AU3,CL02,10,2026-10-32")
    with stops_with("authorizations.csv line 4: start_date '2026-10-32' does not parse"):
        load(export_dir)


# §3: a missing input stops the run
def test_loads_the_five_csvs_as_text_and_stops_if_a_file_or_column_is_missing(export_dir):  # smoke
    export = load(export_dir)
    assert export.center_names == {"C1": "Alder", "C2": "Birch"}
    assert export.home_centers["CL04"] == "C2"
    assert len(export.authorizations) == 6
    assert len(export.sessions) == 39
    assert export.sessions[0].values["duration"] == "120"

    edit(export_dir / "sessions.csv", ",status,", ",state,")
    with stops_with("sessions.csv: missing column status"):
        load(export_dir)

    (export_dir / "therapists.csv").unlink()
    with stops_with("therapists.csv: file is missing"):
        load(export_dir)
