"""The help bot as a Cog container (Week 6): POST /predictions on port 5000."""

from cog import BaseRunner, Input

from finder import Finder


class Runner(BaseRunner):
    def setup(self):
        """Load the model once, when the container starts."""
        self.finder = Finder.load()

    def run(
        self, question: str = Input(description="A question about the app")
    ) -> dict:
        """The help text that answers the question."""
        return self.finder.find(question)
