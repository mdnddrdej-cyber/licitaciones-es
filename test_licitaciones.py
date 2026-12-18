"""Pruebas sin conexión: usan avisos de ejemplo con la forma de la API de SAM.gov."""

import unittest
from datetime import date, datetime, timezone

import licitaciones as L

HOY = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)

EJEMPLO = [
    {"noticeId": "a1", "title": "Janitorial Services - Building 12", "type": "Solicitation",
     "responseDeadLine": "2026-12-22T14:00:00-05:00", "typeOfSetAside": "SBA",
     "fullParentPathName": "VETERANS AFFAIRS, DEPARTMENT OF.NETWORK CONTRACT OFFICE 16",
     "placeOfPerformance": {"city": {"name": "HOUSTON"}, "state": {"code": "TX"}},
     "solicitationNumber": "36C25627Q0001", "uiLink": "https://sam.gov/opp/a1/view", "naicsCode": "561720"},
    {"noticeId": "a2", "title": "Grounds maintenance", "type": "Sources Sought",
     "responseDeadLine": "2027-01-15", "fullParentPathName": "AGRICULTURE, DEPARTMENT OF",
     "uiLink": "https://sam.gov/opp/a2/view"},
    {"noticeId": "a3", "title": "Old award", "type": "Award Notice"},
    {"noticeId": "a4", "title": "Expired", "type": "Solicitation", "responseDeadLine": "2026-12-01T10:00:00-05:00"},
    {"noticeId": "a1", "title": "Janitorial Services - Building 12 (duplicate)", "type": "Solicitation"},
    {"noticeId": "a5", "title": "No deadline", "type": "Special Notice", "responseDeadLine": None},
]


class Pruebas(unittest.TestCase):
    def test_limpiar_quita_adjudicadas_vencidas_y_repetidas(self):
        utiles = L.limpiar([dict(a) for a in EJEMPLO], HOY)
        self.assertEqual([a["noticeId"] for a in utiles], ["a1", "a2", "a5"])

    def test_resumir_en_espanol(self):
        a = L.limpiar([dict(EJEMPLO[0])], HOY)[0]
        r = L.resumir(a, HOY)
        self.assertEqual(r["tipo"], "Pedido de ofertas")
        self.assertEqual(r["reserva"], "Solo pequeñas empresas")
        self.assertEqual(r["lugar"], "Houston, TX")
        self.assertEqual(r["agencia"], "Department of Veterans Affairs (Network Contract Office 16)")
        self.assertEqual(r["limite"], "22 de diciembre de 2026")
        self.assertEqual(r["dias"], 4)

    def test_nombre_oficina(self):
        self.assertEqual(L.nombre_oficina("INTERIOR, DEPARTMENT OF THE"), "Department of the Interior")
        self.assertEqual(L.nombre_oficina("US EMBASSY BOGOTA"), "US Embassy Bogota")

    def test_sin_reserva_es_abierta(self):
        a = L.limpiar([dict(EJEMPLO[1])], HOY)[0]
        self.assertEqual(L.resumir(a, HOY)["reserva"], "Abierta a todas las empresas")

    def test_lugar_usa_respaldo_cuando_falta(self):
        self.assertEqual(L.lugar({"placeOfPerformance": {"zip": "95252"},
                                  "officeAddress": {"city": "SACRAMENTO", "state": "CA"}}),
                         "Código postal 95252 (oficina en Sacramento, CA)")
        self.assertEqual(L.lugar({"placeOfPerformance": {"city": {"name": "CARTAGENA"}, "state": {"code": "CO-BOL"},
                                                         "country": {"code": "COL"}}}),
                         "Cartagena, CO-BOL (fuera de EE. UU.)")
        self.assertEqual(L.lugar({}), "No indicado")

    def test_none_es_abierta(self):
        a = {"noticeId": "x", "type": "Solicitation", "typeOfSetAside": "NONE"}
        self.assertEqual(L.resumir(L.limpiar([a], HOY)[0], HOY)["reserva"], "Abierta a todas las empresas")

    def test_salidas_se_generan(self):
        items = [L.resumir(a, HOY) for a in L.limpiar([dict(a) for a in EJEMPLO], HOY)]
        por_rubro = {"561720": items, "561730": []}
        md = L.hacer_markdown(por_rubro, date(2026, 12, 11), date(2026, 12, 18))
        web = L.hacer_html(por_rubro, date(2026, 12, 11), date(2026, 12, 18))
        self.assertIn("Limpieza de edificios", md)
        self.assertIn("No hubo avisos nuevos", md)
        self.assertIn("quedan 4 días", md)
        self.assertIn("class='urgente'", web)
        self.assertNotIn("api_key", web + md)


if __name__ == "__main__":
    unittest.main()
