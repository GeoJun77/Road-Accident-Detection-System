"""Local authority district codes, mapped to the districts as they exist in 2025.

Between 2015 and 2025 several English districts were merged into new unitary authorities, and two
metropolitan districts got new ONS codes. STATS19 records the code in force at the time of the collision,
so the same road can carry one code before the change and another after it. Hotspots are found district
by district (04_clustering.py), so without this mapping a junction in, say, Bournemouth would be split
into two groups (2015-2018 and 2019-2025) and could fail to reach the minimum size in either.

Every old code is replaced by the code of the district that contains it in 2025. The recorded code is kept
in a separate column by 03_features.py. Successors from the ONS local government reorganisation orders;
03_features.py checks that no mapped-from code is still in use after its change, and the mapping was
checked against the data: each old district's collisions sit next to collisions of its successor.
"""

DISTRICT_SUCCESSOR = {
    # 2019: Dorset
    "E06000028": "E06000058",   # Bournemouth            -> Bournemouth, Christchurch and Poole
    "E06000029": "E06000058",   # Poole                  -> Bournemouth, Christchurch and Poole
    "E07000048": "E06000058",   # Christchurch           -> Bournemouth, Christchurch and Poole
    "E07000049": "E06000059",   # East Dorset            -> Dorset
    "E07000050": "E06000059",   # North Dorset           -> Dorset
    "E07000051": "E06000059",   # Purbeck                -> Dorset
    "E07000052": "E06000059",   # West Dorset            -> Dorset
    "E07000053": "E06000059",   # Weymouth and Portland  -> Dorset
    # 2019: Suffolk
    "E07000201": "E07000245",   # Forest Heath           -> West Suffolk
    "E07000204": "E07000245",   # St Edmundsbury         -> West Suffolk
    "E07000205": "E07000244",   # Suffolk Coastal        -> East Suffolk
    "E07000206": "E07000244",   # Waveney                -> East Suffolk
    # 2020: Buckinghamshire
    "E07000004": "E06000060",   # Aylesbury Vale         -> Buckinghamshire
    "E07000005": "E06000060",   # Chiltern               -> Buckinghamshire
    "E07000006": "E06000060",   # South Bucks            -> Buckinghamshire
    "E07000007": "E06000060",   # Wycombe                -> Buckinghamshire
    # 2021: Northamptonshire
    "E07000150": "E06000061",   # Corby                  -> North Northamptonshire
    "E07000152": "E06000061",   # East Northamptonshire  -> North Northamptonshire
    "E07000153": "E06000061",   # Kettering              -> North Northamptonshire
    "E07000156": "E06000061",   # Wellingborough         -> North Northamptonshire
    "E07000151": "E06000062",   # Daventry               -> West Northamptonshire
    "E07000154": "E06000062",   # Northampton            -> West Northamptonshire
    "E07000155": "E06000062",   # South Northamptonshire -> West Northamptonshire
    # 2023: Cumbria
    "E07000026": "E06000063",   # Allerdale              -> Cumberland
    "E07000028": "E06000063",   # Carlisle               -> Cumberland
    "E07000029": "E06000063",   # Copeland               -> Cumberland
    "E07000027": "E06000064",   # Barrow-in-Furness      -> Westmorland and Furness
    "E07000030": "E06000064",   # Eden                   -> Westmorland and Furness
    "E07000031": "E06000064",   # South Lakeland         -> Westmorland and Furness
    # 2023: North Yorkshire
    "E07000163": "E06000065",   # Craven                 -> North Yorkshire
    "E07000164": "E06000065",   # Hambleton              -> North Yorkshire
    "E07000165": "E06000065",   # Harrogate              -> North Yorkshire
    "E07000166": "E06000065",   # Richmondshire          -> North Yorkshire
    "E07000167": "E06000065",   # Ryedale                -> North Yorkshire
    "E07000168": "E06000065",   # Scarborough            -> North Yorkshire
    "E07000169": "E06000065",   # Selby                  -> North Yorkshire
    # 2019 then 2023: Somerset
    "E07000190": "E06000066",   # Taunton Deane          -> (Somerset West and Taunton) -> Somerset
    "E07000191": "E06000066",   # West Somerset          -> (Somerset West and Taunton) -> Somerset
    "E07000246": "E06000066",   # Somerset West and Taunton -> Somerset
    "E07000187": "E06000066",   # Mendip                 -> Somerset
    "E07000188": "E06000066",   # Sedgemoor              -> Somerset
    "E07000189": "E06000066",   # South Somerset         -> Somerset
    # 2025: new codes, same areas
    "E08000016": "E08000038",   # Barnsley
    "E08000019": "E08000039",   # Sheffield
}
