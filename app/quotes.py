"""Daily words of encouragement for gardeners (written for this app)."""

QUOTES = (
    "Water a little every day; a garden remembers who keeps showing up.",
    "Small weeds pulled today are big weeds you never meet.",
    "A harvest is many ordinary mornings added together.",
    "Seeds do not hurry, yet they arrive. Keep going.",
    "Ten minutes in your plot is better than a plan you never start.",
    "Roots grow before leaves do. Trust the work you cannot see.",
    "Missed a day? The soil holds no grudge. Come back today.",
    "Care for the soil and the soil will care for the crop.",
    "Every gardener has lost a plant. The good ones plant again.",
    "Look closely and often; problems are easiest to fix when small.",
    "Patience is also a garden tool.",
    "What you tend grows. Choose what you tend.",
    "A tidy path starts with one stone moved.",
    "Compost your mistakes; they feed the next season.",
    "Sun and rain do their part. Yours is to return.",
    "Plant for today, weed for tomorrow, rest without guilt.",
    "Slow progress is still green progress.",
    "Share your extra harvest; a garden grows neighbours too.",
    "Write down what you planted. Memory fades, a log does not.",
    "Rotate your crops, and give your own habits fresh ground.",
    "The first sprout rewards the one who waited.",
    "Do not pull the seedling to see if it is growing.",
    "A little mulch today saves much watering later.",
    "Consistency beats intensity, especially in dry weather.",
    "Be gentle with new shoots, and with yourself as a new gardener.",
    "Each season teaches. Stay long enough to learn.",
    "Check the leaves, feel the soil, then decide.",
    "Good neighbours keep to their plot and lend a hand.",
    "Start where you are, with the bed you have.",
    "The best fertilizer is your regular presence.",
    "Finish the day with clean tools; tomorrow will start easier.",
)


def quote_of_the_day(day):
    """One quote per calendar day, the same for everyone, cycling through the list."""
    return QUOTES[day.toordinal() % len(QUOTES)]
