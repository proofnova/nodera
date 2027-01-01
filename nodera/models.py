"""Reviewed local predictors and the public S05 holdout (history, next bit).

The holdout is frozen and independent of the island. The two models count bits
in a different-sized suffix and predict zero on ties.
"""

WINDOWS = {"short": 8, "long": 32}
VALIDATION = (
    ("00010110001111100111110000001001", 0),
    ("11111101101111111110101111110110", 1),
    ("00000100010001001100000000011000", 0),
    ("10000010111011011010010010111011", 1),
    ("10001000001000010100111100011000", 0),
    ("00000000111100110010011001111010", 0),
    ("10010111000101100100111011010001", 1),
    ("00010111101111111100111000100100", 0),
    ("01101101001010100101101101010111", 1),
    ("11110001101110001010010101001110", 1),
    ("00101011111001011000111100110101", 1),
    ("01101101111110010010010100011011", 0),
    ("11101111010110001010100011111111", 0),
    ("11110111100110001010101011101101", 0),
    ("00110111010000110000111010110011", 1),
    ("10111011100100001110101000010110", 1),
    ("00100000001001100000100011100000", 1),
    ("01110101110011111010000001000110", 0),
    ("01000000110011011011010011110100", 1),
    ("11111011011100110010100001011110", 1),
)


def predict(model: str, history) -> int:
    """Predict the next local bit from a chronological sequence of bits."""
    recent = history[-WINDOWS[model] :]
    return int(2 * sum(recent) > len(recent))


def validate(model: str) -> int:
    return sum(predict(model, list(map(int, bits))) == actual for bits, actual in VALIDATION)
