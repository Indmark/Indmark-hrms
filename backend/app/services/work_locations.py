"""
Official Indmark work locations (company / unit / GST master list).

Re-applied to the saved data on every start, so edit the units here rather than in the
data file. latitude / longitude are the GPS attendance pin (right-click the building in
Google Maps and click the coordinates to copy them). Attendance allows 500 m around the pin,
so leave them out until the exact position is known.
"""
from typing import Dict, List

_FORMTECH = {"companyName": "Indmark Formtech Pvt Ltd", "gstNumber": "27AABCI2289M1Z5"}
_CHAKAN = {"city": "Pune", "state": "Maharashtra", "country": "India", "zipCode": "410501", "isHeadquarters": False}

WORK_LOCATIONS: List[dict] = [
    {
        "_id": "loc_pune_office",
        "name": "Unit 1 Cable Tray, Bhosari",
        **_FORMTECH,
        "street": "Plot No. 375, J Block, MIDC, Bhosari, Pimpri-Chinchwad",
        "city": "Pune",
        "state": "Maharashtra",
        "country": "India",
        "zipCode": "411026",
        # Approximate - on Nigdi Bhosari Road; replace with the exact gate / building pin.
        "latitude": 18.6279,
        "longitude": 73.8344,
        "isHeadquarters": True,
    },
    {
        "_id": "loc_unit_2",
        "name": "Unit 2 Hot Dip Galvanizing, Chakan",
        **_FORMTECH,
        "street": "E Block, Plot No. 11/1, MIDC Road, Alandi Fata, Phase III, Chakan, Kuruli/Nanekarwadi",
        **_CHAKAN,
    },
    # Units 3 and 4 share one campus, so they take the same GPS pin.
    {
        "_id": "loc_unit_3",
        "name": "Unit 3 Solar, Chakan",
        **_FORMTECH,
        "street": "Plot No. E-2/1, Phase III, Chakan MIDC, Kharabwadi",
        **_CHAKAN,
    },
    {
        "_id": "loc_unit_4",
        "name": "Unit 4 Structural Fabrication, Chakan",
        **_FORMTECH,
        "street": "Plot No. E-2/1, Phase III, Chakan MIDC, Kharabwadi",
        **_CHAKAN,
    },
    {
        "_id": "loc_unit_5",
        "name": "Unit 5 Paperform, Chakan",
        "companyName": "Indmark Paperform Pvt Ltd",
        "gstNumber": "27AAECI1046D1Z0",
        "street": "Plot No. E2/1/1, Phase III, Chakan MIDC, Kharabwadi/Nanekarwadi",
        **_CHAKAN,
    },
]

DEFAULT_WORK_LOCATION = WORK_LOCATIONS[0]["name"]

# Demo offices from the original seed that are not Indmark sites.
PLACEHOLDER_LOCATION_IDS = {"loc_blr", "loc_mum", "loc_del", "loc_hyd", "loc_pune"}

# Name Unit 1 was saved under before the unit list existed.
LEGACY_UNIT_1_NAME = "J-Block, Plot No. 375, M.I.D.C., Bhosari, Pune – 411 026, Maharashtra, India"


def apply_work_locations(locations: Dict[str, dict]) -> Dict[str, dict]:
    """Official units first, placeholders dropped, locations added in the app kept (never as HQ)."""
    official = {loc["_id"] for loc in WORK_LOCATIONS}
    others = [(k, v) for k, v in locations.items() if k not in official and k not in PLACEHOLDER_LOCATION_IDS]
    result = {loc["_id"]: dict(loc) for loc in WORK_LOCATIONS}
    for k, v in others:
        result[k] = {**v, "isHeadquarters": False}
    return result
