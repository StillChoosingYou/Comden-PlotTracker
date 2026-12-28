"""Daily words from professional gardeners and horticulturists.

Only attributed lines checked against a source belong here. The writers'
books are old; keep any addition short and name who said it.
"""

_JEKYLL = "Gertrude Jekyll, garden designer"
_BAILEY = "Liberty Hyde Bailey, horticulturist"

QUOTES = (
    ("A garden is a grand teacher.", _JEKYLL),
    ("A garden requires patient labor and attention.", _BAILEY),
    ("The love of gardening is a seed that once sown never dies.", _JEKYLL),
    ("That endless patience upon which the success of the garden depends.",
     "Celia Thaxter, author of An Island Garden"),
    ("Let no one be discouraged by the thought of how much there is to learn.", _JEKYLL),
    ("Weeding is a delightful occupation, especially after summer rain, "
     "when the roots come up clear and clean.", _JEKYLL),
    ("If a person cannot love a plant after he has pruned it, then he has either "
     "done a poor job or is devoid of emotion.", _BAILEY),
    ("It is not enough to cultivate plants well; they must also be used well.", _JEKYLL),
    ("It teaches patience and careful watchfulness; it teaches industry and thrift; "
     "above all, it teaches entire trust.", _JEKYLL),
)


def quote_of_the_day(day):
    """One (words, author) pair per calendar day, the same for everyone, in turn."""
    return QUOTES[day.toordinal() % len(QUOTES)]
