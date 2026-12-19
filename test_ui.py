import unittest
from streamlit.testing.v1 import AppTest
class UI(unittest.TestCase):
    def test_chat(self):
        a=AppTest.from_file('app.py',default_timeout=45).run()
        for i,user in enumerate(['customer','employee','manager']):
            a.text_input[0].input(user)
            a.text_input[1].input("demo")
            a.button[0].click().run()
            self.assertFalse(a.exception)
            self.assertEqual(len(a.button),i+2)
            a.button[-1].click().run()
            self.assertFalse(a.exception)
            self.assertTrue(a.expander)
            a.button[0].click().run()
            self.assertFalse(a.chat_message)
