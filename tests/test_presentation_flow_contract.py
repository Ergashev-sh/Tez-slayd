"""End-to-end contract tests for the user-facing presentation form."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import bot


class PresentationFlowContractTests(unittest.TestCase):
    def _choose_slide_count(self, callback_data):
        async def run():
            callback = AsyncMock()
            callback.data = callback_data
            callback.message.answer = AsyncMock()
            state = AsyncMock()
            with patch.object(bot, "template_keyboard") as keyboard:
                keyboard.return_value = "template-keyboard"
                await bot.choose_slide_count(callback, state)
            return callback, state, keyboard

        return asyncio.run(run())

    def test_bot_keyboard_offers_each_integer_from_10_through_25(self):
        keyboard = bot.slide_keyboard()
        counts = [
            int(button.callback_data.split(":", 1)[1])
            for row in keyboard.inline_keyboard
            for button in row
            if button.callback_data and button.callback_data.startswith("slides:")
        ]
        self.assertEqual(counts, list(range(10, 26)))

    def test_ten_slide_choice_advances_to_template_step(self):
        callback, state, keyboard = self._choose_slide_count("slides:10")
        state.update_data.assert_awaited_once_with(slide_count=10)
        state.set_state.assert_awaited_once_with(bot.PresentationForm.template)
        self.assertIn("10 ta slayd tanlandi.", callback.message.answer.await_args.args[0])
        self.assertEqual(callback.message.answer.await_args.kwargs["reply_markup"], "template-keyboard")
        keyboard.assert_called_once_with()

    def test_fifteen_slide_choice_advances_to_template_step(self):
        callback, state, _ = self._choose_slide_count("slides:15")
        state.update_data.assert_awaited_once_with(slide_count=15)
        state.set_state.assert_awaited_once_with(bot.PresentationForm.template)
        self.assertIn("15 ta slayd tanlandi.", callback.message.answer.await_args.args[0])

    def test_twelve_slide_choice_advances_to_template_step(self):
        callback, state, _ = self._choose_slide_count("slides:12")
        state.update_data.assert_awaited_once_with(slide_count=12)
        state.set_state.assert_awaited_once_with(bot.PresentationForm.template)
        self.assertIn("12 ta slayd tanlandi.", callback.message.answer.await_args.args[0])

    def test_slide_count_above_25_does_not_advance_flow(self):
        callback, state, _ = self._choose_slide_count("slides:26")
        state.update_data.assert_not_awaited()
        state.set_state.assert_not_awaited()
        self.assertIn("10 tadan 25 tagacha", callback.message.answer.await_args.args[0])

    def test_malformed_slide_count_does_not_advance_flow(self):
        callback, state, _ = self._choose_slide_count("slides:many")
        state.update_data.assert_not_awaited()
        state.set_state.assert_not_awaited()
        self.assertIn("Slayd soni noto‘g‘ri", callback.message.answer.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
