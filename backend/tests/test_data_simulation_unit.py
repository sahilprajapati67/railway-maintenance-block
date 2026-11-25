"""Database-independent checks for read-only data/simulation metadata."""

from app.api.v1.endpoints.data_simulation import list_data_sources


class _Rows:
    def all(self):
        return [("SIMULATED", 3)]


class _Database:
    def execute(self, _statement):
        return _Rows()


def test_source_manifest_metadata_and_simulated_connectors():
    response = list_data_sources(db=_Database(), _user=None)
    dataset = response["datasets"][0]
    assert dataset["display_name"] == "Synthetic — authored for this project"
    assert dataset["classification"] == "simulated"
    assert dataset["provider"] == "RailSync project (authored dataset)"
    assert dataset["source_url"] is None
    assert dataset["record_counts"]["stations"] == 3
    assert [connector["name"] for connector in response["connectors"]] == [
        "TMS", "SMMS", "TDMS", "COA", "Timetable", "Forecast"
    ]
    assert all(connector["label"] == "SIMULATED adapter" for connector in response["connectors"])
    assert response["simulation_time_scale"]["explanation"] == (
        "At 1×, 1 real minute = 1 simulated hour."
    )
