"""Text-to-image prompt for 3D-ready mascot references.

Reuses only the simplicity and colour rules of the ip-as-logo skill. Its lower-left,
cropped composition is deliberately absent: image-to-3D needs a centred, uncropped,
front-facing full body (ADR 0001).
"""

TEMPLATE = (
    "a cute chibi 3D character render of a {subject}, front view, centered, full body visible, "
    "standing upright, plain flat light grey background (#d9d9d9), soft even studio lighting, "
    "no cast shadow, no ground shadow, flat cel-shaded colours, "
    "extremely simple rounded chunky shapes, thick soft forms, no thin parts, "
    "exactly two main body colours: {colour_a} and {colour_b}, "
    "two simple solid black oval eyes, tiny smile, no outlines, no text, no accessories"
)

SPIKE_SUBJECTS = [
    "round blob creature",
    "little ghost",
    "chibi cat with round ears",
    "chibi bear with round ears",
    "bunny with two rounded ears",
    "chubby penguin",
    "baby otter",
    "small round robot with a rounded antenna ball",
    "smiling cloud creature",
    "little frog",
]


def build_prompt(subject: str, colour_a: str = "soft orange", colour_b: str = "cream white",
                 accessories: bool = False) -> str:
    """accessories=True keeps a hat, scarf or bow that the subject itself asks for."""
    prompt = TEMPLATE.format(subject=subject, colour_a=colour_a, colour_b=colour_b)
    return prompt.removesuffix(", no accessories") if accessories else prompt
