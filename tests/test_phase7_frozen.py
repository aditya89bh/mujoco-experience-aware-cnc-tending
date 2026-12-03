"""The system under Phase 7 evaluation is frozen (items 03-04).

A failing digest here means code the evaluated controllers run has
changed. Do not update a digest to make this pass during the evaluation:
version the change and label any re-run as post-fix (protocol rule 1).
"""

from cnc_tending.evaluation.fingerprints import (
    CONTROLLER_PACKAGES,
    controller_fingerprint,
    digests,
)

FROZEN = {
    "strategy": "b6773a951dfcee21b4f75566354f4eea463e50743fee4d7f9d0a1e98aabbcc56",
    "memory/v3": "45bd3c26b67aa36296c91630d83054890501d3c6bb69ede4a0ad93849ce1b6d8",
    "recovery": "f201e7a6c61ff67bc561e198564b0e7021d3f4834d9173f6213e8a10f542600e",
    "tending": "85fddda1fb2d33f1b4b26bb89fdb1deb991d85c5ba746d4e38713fbb1e920d17",
    "manipulation": "62df67e21fa2a9af1d5c56ae095578eebe11e9505d852ffe216d0f5c85304cc7",
    "machine": "3c48db69d2ad128ab45324247806c0f74a26ad3515320c42bcc8e3cd1706026b",
    "robot": "c9b069b516237b70ab051831e6a40995e393fd3e593a0116d6f2fda2cc151016",
    "environment": "a53b7aa1bd48d7534a32e03fbf075e116eebb02d4fda940287d16bd32b810ead",
    "fixtures": "3d21890271c9e846b0b609a2c79779df997682b62eac1c648665431dccdd9193",
    "models": "8b7337bd7525318b7f846c001333676303e962e072ee09729bfc52d8e7ed25cc",
    "failures": "3097f71c08b54b88137de07f121d0c75a9a847d6525e6a5781518abc31fadeb0",
}
CONTROLLER_FINGERPRINTS = {
    "fixed": "a5ec9de36b53fbfcc620199a348066b02344c21a4140f744ea65e414704bfcf1",
    "tuned-v3": "e7f9317aa0c62126dfb211e8d6ffaadf770fc3e46a8d46d451fce762c66f48e7",
    "memory-structured-v3":
        "a2196777a930f4cce6be596e7cf01503d1a18cc7d324b2d38795d9633dd2cfb7",
    "memory-hybrid-v3":
        "a2196777a930f4cce6be596e7cf01503d1a18cc7d324b2d38795d9633dd2cfb7",
    "memory-disabled-v3":
        "a2196777a930f4cce6be596e7cf01503d1a18cc7d324b2d38795d9633dd2cfb7",
}


def test_package_digests_are_frozen() -> None:
    assert digests() == FROZEN


def test_controller_fingerprints_are_frozen() -> None:
    found = digests()
    assert {c: controller_fingerprint(c, found) for c in CONTROLLER_PACKAGES} \
        == CONTROLLER_FINGERPRINTS
