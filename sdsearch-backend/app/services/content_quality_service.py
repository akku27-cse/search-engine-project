from app.utils.text_normalizer import terms


def estimate(content, title, headings):
    vocabulary = len(terms(content))
    length = min(1, len(content) / 2400)
    variety = min(1, vocabulary / 150)
    return round(0.5 * length + 0.35 * variety + 0.1 * bool(title) + 0.05 * bool(headings), 5)
