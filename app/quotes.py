"""Daily words for gardeners.

Name an author only for a line checked against a source.
"""

_JEKYLL = "Gertrude Jekyll, garden designer"
_BAILEY = "Liberty Hyde Bailey, horticulturist"

_ATTRIBUTED = (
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

# General encouragement supplied by the project owner: no author is claimed.
_GENERAL = (
    "A great gardener doesn't wait for the perfect season; they learn to grow through every season.",
    "Gardening teaches you that consistency matters more than intensity. A little care every day creates a beautiful garden.",
    "You cannot rush a seed into becoming a flower. Growth takes patience, attention, and time.",
    "A professional gardener knows that beautiful gardens are not built in a day; they are nurtured day by day.",
    "Don't just admire the flowers. Learn to appreciate the roots, the soil, and the hard work behind every bloom.",
    "The secret to a thriving garden isn't having a green thumb. It's having the discipline to show up every day.",
    "Even when you cannot see progress above the soil, something beautiful may be growing underneath.",
    "Be consistent like the gardener who waters their plants even when the sky refuses to rain.",
    "Your garden reflects your habits. Neglect it, and it fades. Nurture it, and it flourishes.",
    "Every day you show up for your garden is another day you invest in its future.",
    "Don't be discouraged by slow growth. Even the strongest trees started as tiny seeds.",
    "A gardener's greatest achievement isn't growing the biggest flower, but maintaining a garden that continues to bloom.",
    "Water your dreams with consistency, feed them with discipline, and let patience do the rest.",
    "Some days you'll plant, some days you'll prune, and some days you'll simply wait. All are part of growing.",
    "Gardening is not about controlling nature; it's about learning to work with time, patience, and consistency.",
    "The gardener who quits because a seed hasn't grown will never experience the beauty of its bloom.",
    "Remember, flowers don't compete with one another to bloom. They simply grow at their own pace.",
    "A garden doesn't become beautiful because of one extraordinary day of work, but because of countless ordinary days of care.",
    "Success is like gardening: what you consistently nurture today becomes what you proudly harvest tomorrow.",
    "Never underestimate the power of showing up. A garden survives not through occasional attention, but through consistent care.",
    "Don't be a gardener who only works when the flowers bloom. Be the gardener who keeps working even when all they can see is dirt. That's where consistency, patience, and greatness begin.",
)

# Alternate so attributed lines are spread through the month.
QUOTES = tuple(
    item
    for index in range(max(len(_ATTRIBUTED), len(_GENERAL)))
    for item in (
        ([(_GENERAL[index], None)] if index < len(_GENERAL) else [])
        + ([_ATTRIBUTED[index]] if index < len(_ATTRIBUTED) else [])
    )
)


def quote_of_the_day(day):
    """One (words, author or None) pair per calendar day, the same for everyone."""
    return QUOTES[day.toordinal() % len(QUOTES)]
