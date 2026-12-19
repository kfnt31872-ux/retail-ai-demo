import unittest
from streamlit.testing.v1 import AppTest
class UI(unittest.TestCase):
    def test_chat(self):
        a=AppTest.from_file('app.py',default_timeout=155).run()
        for i,user in enumerate(['customer','employee','manager']):
            a.text_input[0].input(user)
            a.text_input[1].input("demo")
            a.button[0].click().run()
            self.assertFalse(a.exception)
            self.assertEqual(len(a.button),i+2)
            a.button[-1].click().run()
            self.assertFalse(a.exception)
            self.assertTrue(a.expander)
            self.assertFalse(any("Открыть фрагмент" in x.value for x in a.markdown))
            a.button[0].click().run()
            self.assertFalse(a.chat_message)

class Regression(unittest.TestCase):
    def test_queue(self):
        from rag import RequestQueue
        from concurrent.futures import ThreadPoolExecutor
        gate=RequestQueue()
        self.assertTrue(gate.acquire(1))
        with ThreadPoolExecutor(1) as pool:
            follow=pool.submit(gate.acquire,2)
            from concurrent.futures import TimeoutError
            with self.assertRaises(TimeoutError):follow.result(timeout=0.15)
            gate.release()
            self.assertTrue(follow.result())
            gate.release()

    def test_topics(self):
        from rag import Catalog,reply
        from unittest.mock import patch
        cat=Catalog()
        self.assertEqual(reply(cat,'manager','мотивация сотрудников')[0],'clarify')
        self.assertEqual(reply(cat,'employee','премии сотрудников')[0],'refuse')
        with patch("rag.infer",return_value="НЕТ") as model:
            for q,needle in [('премии за наставничество РЦ','Расчет и выплата'),('Как аудит A4 влияет на премию?','Аудит'),('премии по программе ПМП','Единовременная премия')]:
                model.reset_mock()
                reply(cat,'manager',q)
                self.assertTrue(model.called,q)
                self.assertIn(needle,model.call_args.args[2]['sources'][0][1])
