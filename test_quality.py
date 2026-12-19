import unittest
from unittest.mock import patch
from rag import Catalog, reply, grounded, focused, bonus_intent

class Quality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat=Catalog()

    def test_thresholds(self):
        src=[("ПМП","Превышение плана более чем на 20%, экономия более 50 000 руб.")]
        question="За что премия по ПМП?"
        self.assertTrue(grounded(question,src[0][1],src))
        for bad in ["Выполнение плана", "Превышение плана на 20%, экономия более 50 000 руб.", "Превышение плана более чем на 20%, экономия до 50 000 руб.", "Превышение плана более чем на 20%"]:
            self.assertFalse(grounded(question,bad,src))

    def test_paraphrases(self):
        for q in ["Можно ли оплатить часть чека бонусами?", "Какой процент чека можно оплатить бонусами?", "Сколько можно списать баллами?"]:
            self.assertEqual(bonus_intent(q),"payment")
            with patch('rag.infer',return_value='Можно оплатить 100% чека.'):
                kind,text,refs=reply(self.cat,'customer',q)
                self.assertEqual(kind,"source")
                self.assertIn("до 50%",text)
                self.assertNotIn("100%",text)
                self.assertTrue(self.cat.allowed("customer",refs[0]))

    def test_omitted_limits(self):
        q="За что выплачивают премию по программе ПМП?"
        for role in ["customer","employee"]:
            self.assertEqual(reply(self.cat,role,q),("refuse","",[]))
        with patch("rag.infer",return_value="За выполнение плановых показателей."):
            kind,text,refs=reply(self.cat,"manager",q)
            self.assertEqual(kind,"source")
            self.assertIn("более чем на 20%",text)
            self.assertIn("более 50 000",text)
