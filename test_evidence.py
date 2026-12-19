import unittest
from unittest.mock import patch

from evidence import blocks, conflict, consistent
from rag import Catalog, reply

class EvidenceChecks(unittest.TestCase):
    def test_deadlines_keep_predicates(self):
        src = "Реакция оператора за 2 часа.\nУстранение проблемы за 5 часов."
        self.assertTrue(consistent("Реакция оператора за 2 часа.",src))
        self.assertFalse(consistent("Реакция оператора за 5 часов.",src))

    def test_no_new_actor(self):
        self.assertFalse(consistent("Подтверждает оператор.", "Подтверждает курьер."))

    def test_context_retains_qualification(self):
        self.assertFalse(consistent("Перенос встречи.", "Перенос встречи по согласованию с заказчиком."))

    def test_negative_clause(self):
        self.assertFalse(consistent("Контролер принимает заявки.", "Контролер не принимает заявки."))

    def test_conflict(self):
        a="Групповая отгрузка заказов проходит каждую пятницу в первой половине дня."
        self.assertTrue(conflict(a,[a.replace("пятницу","среду")]))
        self.assertFalse(conflict(a,[a]))

    def test_parent_and_subitems(self):
        sections=blocks("### Раздел\n1. Документы\n    * Накладная\n2. Оповещение\n    * Письмо")
        self.assertEqual(len(sections),2)
        self.assertIn("Накладная",sections[0])
        self.assertNotIn("Письмо",sections[0])

    def test_acl_level_change_during_inference(self):
        c=Catalog()
        key=c.db["customer"][1][0]
        chunk=c.rows[key][1]["chunks"][int(key.rsplit("-",1)[1])]
        def revise(*args):
            chunk[0]=2
            return "Да."
        with patch.object(c,"search",return_value=[key]),patch("rag.infer",side_effect=revise):
            self.assertEqual(reply(c,"customer","Когда начисляют баллы?"),("refuse","",[]))
        self.assertFalse(c.allowed("customer",key))

    def test_strict_boundary(self):
        from evidence import compatible_amount
        above="Свыше 35 000 руб. сумма требует согласования."
        self.assertTrue(compatible_amount("Смета 38 тыс. рублей",above))
        self.assertFalse(compatible_amount("Смета 32 тыс. рублей",above))
        self.assertIsNone(compatible_amount("Смета 35 тыс. рублей",above))

    def test_scope_and_conditions(self):
        from evidence import need_scope, blocks
        self.assertTrue(need_scope("Какой у нас порядок действий?"))
        self.assertFalse(need_scope("Какой у нас порядок приемки отгрузки в филиале?"))
        self.assertIn("Если",blocks("Если есть риск:\n1. Закрыть смену.")[1])

    def test_correct_typo(self):
        from quality_search import correction
        self.assertEqual(correction("возудх",{"воздух":8}),"воздух")
        self.assertEqual(correction("спикер",{"стикер":8, "спинер":8}),"спикер")

    def test_list_indexes_not_amounts(self):
        from rag import grounded
        data=[('Приемка','4. Уведомить за 9 календарных дней.')]
        self.assertFalse(grounded('Когда уведомить?', 'Уведомить за 4 календарных дня.',data))
        self.assertFalse(grounded('Когда уведомить?', 'Уведомить за 9 рабочих дней.',data))
        self.assertTrue(grounded('Когда уведомить?', 'Уведомить за 9 календарных дней.',data))

    def test_no_title_only_quote(self):
        from evidence import excerpt_relevant
        self.assertFalse(excerpt_relevant("Сколько времени?", "Общие требования:"))
