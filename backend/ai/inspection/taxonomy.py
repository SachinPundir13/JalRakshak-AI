"""Central infrastructure damage taxonomy using stable category identifiers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class DamageCategory:
    category_id: str
    label: str
    description: str
    qualifies: tuple[str, ...]
    does_not_qualify: tuple[str, ...]


CATEGORIES: tuple[DamageCategory, ...] = (
    DamageCategory("LEAKAGE", "Visible water leakage", "Water visibly escaping from water infrastructure.", ("Visible flow or spray from a pipe, fitting, valve, or tap while not in intended use.",), ("Wet pavement without a visible source.", "Condensation or rainwater.")),
    DamageCategory("PIPE_DAMAGE", "Damaged pipe", "A pipe with visible cracking, breakage, deformation, or separation.", ("Visible crack, hole, collapse, or separated pipe joint.",), ("A pipe that is merely old, dirty, or partly obscured.")),
    DamageCategory("TAP_DAMAGE", "Damaged public tap", "A public water tap that is visibly broken or physically defective.", ("Missing or broken handle, spout, or fixture.",), ("A closed tap or a tap with no visible defect.")),
    DamageCategory("WATERLOGGING", "Waterlogging", "Visible pooled water associated with a reported water-service incident; its cause is not inferred.", ("Standing water visibly associated with a documented water-infrastructure report.",), ("Rainwater pooling whose source is not established.")),
    DamageCategory("TANK_OVERFLOW", "Tank overflow", "Water visibly overflowing from a storage tank or reservoir.", ("Water crossing the tank rim or an overflow outlet.",), ("A full tank without visible overflow.")),
    DamageCategory("TANK_DAMAGE", "Tank damage", "Visible physical cracking, breakage, or deterioration of water storage.", ("Structural crack, hole, or broken tank component.",), ("Staining or normal surface variation alone.")),
    DamageCategory("CORROSION", "Corrosion", "Visible corrosion affecting a water infrastructure component.", ("Clearly visible rust or material corrosion on a pipe, valve, fitting, or tank.",), ("Discoloration whose cause cannot be identified visually.")),
    DamageCategory("VALVE_DAMAGE", "Valve damage", "A valve or fitting that is visibly broken, detached, or deformed.", ("A visibly fractured or detached valve body or handle.",), ("A valve whose operating state is not apparent from the image.")),
    DamageCategory("OTHER_DAMAGE", "Other infrastructure damage", "Visible water infrastructure damage not covered by another category.", ("A clear physical defect on water infrastructure outside the named classes.",), ("Damage to unrelated objects or an unclear scene.")),
    DamageCategory("UNCERTAIN", "Uncertain", "The image does not support a reliable visual classification.", ("Image is ambiguous, obstructed, low quality, or does not show relevant infrastructure.",), ("Use this when evidence is insufficient; do not force a damage label.")),
)

BY_ID = {item.category_id: item for item in CATEGORIES}
LEGACY_MODEL_LABELS = {
    "visible_water_leakage": "LEAKAGE",
    "damaged_pipeline": "PIPE_DAMAGE",
    "broken_public_tap": "TAP_DAMAGE",
    "waterlogging": "WATERLOGGING",
    "infrastructure_damage": "OTHER_DAMAGE",
}


def get_category(category_id: str) -> DamageCategory | None:
    return BY_ID.get(category_id)


def supported_category_ids() -> list[str]:
    return [item.category_id for item in CATEGORIES]
