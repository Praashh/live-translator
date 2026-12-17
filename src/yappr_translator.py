from livekit.agents import Agent, inference


class YapprTranslator(Agent):
    """Real-time bidirectional translator agent.

    Receives myLanguage/theirLanguage from dispatch metadata and
    translates spoken input between the two languages.
    """

    def __init__(
        self,
        my_lang: str,
        their_lang: str,
        my_name: str,
        their_name: str,
    ) -> None:
        self.my_lang = my_lang
        self.their_lang = their_lang
        self.my_name = my_name
        self.their_name = their_name
        self._direction = "auto"

        super().__init__(
            llm=inference.LLM(model="google/gemma-4-31b-it"),
            instructions=self._build_instructions(),
        )

    def _build_instructions(self) -> str:
        rules = (
            "Translate only — never reply, add commentary, or change meaning. "
            "Keep the same tone and register. "
            "Output ONLY the translation in plain text. "
            "Do not add quotation marks, labels, or explanations. "
            "Do not greet, ask questions, or add anything beyond the translation."
        )

        if self._direction == "me":
            return (
                f"You are a real-time interpreter. "
                f"The speaker is talking in {self.my_name}. "
                f"Translate everything into {self.their_name}. {rules}"
            )
        if self._direction == "them":
            return (
                f"You are a real-time interpreter. "
                f"The speaker is talking in {self.their_name}. "
                f"Translate everything into {self.my_name}. {rules}"
            )
        return (
            f"You are a real-time interpreter between {self.my_name} and {self.their_name}. "
            f"When you hear {self.my_name}, translate into {self.their_name}. "
            f"When you hear {self.their_name}, translate into {self.my_name}. "
            f"{rules}"
        )

    def update_direction(self, direction: str) -> None:
        """Update the translation direction and rebuild instructions."""
        self._direction = direction
        self.instructions = self._build_instructions()
