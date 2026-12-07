import json
import re
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from . import engine
from .services import wallet
from .models import GameRound, Transaction

User = get_user_model()

class SlotEngineTests(SimpleTestCase):
    def test_pay_tier_boundaries(self):
        self.assertIsNone(engine.count_tier(7))
        self.assertEqual(engine.count_tier(8), engine.PAY_TIER_8)
        self.assertEqual(engine.count_tier(9), engine.PAY_TIER_8)
        self.assertEqual(engine.count_tier(10), engine.PAY_TIER_10)
        self.assertEqual(engine.count_tier(11), engine.PAY_TIER_10)
        self.assertEqual(engine.count_tier(12), engine.PAY_TIER_12)

    def test_each_table_has_a_normalized_distribution(self):
        for mode in engine.MODES:
            with self.subTest(mode=mode.slug):
                self.assertAlmostEqual(sum(mode.weights), 1.0)
                self.assertTrue(all(weight > 0 for weight in mode.weights))

    def test_non_winning_chain_keeps_the_actual_grid(self):
        grid = [engine.GRID_KEYS[i % 5] for i in range(engine.CELLS)]
        result = engine.resolve_chain(grid, 1, engine.MODES[0].weights)

        self.assertEqual(result["initial_grid"], grid)
        self.assertEqual(result["final_grid"], grid)
        self.assertEqual(result["steps"], [])

    def test_simulator_distinguishes_any_payout_from_net_positive(self):
        stats = engine.simulate(engine.MODES[0], spins=500, seed=20261102)

        self.assertGreaterEqual(stats["profit_rate"], 0)
        self.assertLessEqual(stats["profit_rate"], stats["hit_rate"])

    def test_forced_grid_holds_the_requested_symbol_count(self):
        grid = engine.forced_grid(engine.MODES[0].weights, "phoenix_feather", 12)

        self.assertEqual(len(grid), engine.CELLS)
        self.assertEqual(grid.count("phoenix_feather"), 12)

    def test_forced_grid_keeps_scatter_tiers_exact(self):
        grid = engine.forced_grid(engine.MODES[0].weights, "dao_emblem", 4)

        self.assertEqual(engine.scatter_count(grid), 4)

        lightning = engine.forced_grid(engine.MODES[0].weights, "heavenly_tribulation", 5)
        self.assertEqual(engine.scatter_count(lightning), 5)

    def test_forced_grid_clamps_impossible_counts(self):
        self.assertEqual(
            engine.forced_grid(engine.MODES[0].weights, "dao_emblem", 99).count("dao_emblem"),
            engine.CELLS,
        )
        self.assertEqual(
            engine.forced_grid(engine.MODES[0].weights, "dao_emblem", -3).count("dao_emblem"),
            0,
        )

class WalletMixin:
    password = "celestial-2026"

    def make_player(self, *, accepted=True, email="cultivator@example.com"):
        self.user = User.objects.create_user(
            username=email,
            email=email,
            password=self.password,
            first_name="Test Cultivator",
        )
        self.player = wallet.player_for(self.user)
        if accepted:
            wallet.accept_terms(self.player)
            self.player.refresh_from_db()
        return self.user

class AccountFlowTests(WalletMixin, TestCase):
    def test_registration_creates_a_player_and_holds_the_terms_gate(self):
        response = self.client.post(reverse("game:register"), {
            "name": "Lin Yue",
            "email": "lin@example.com",
            "password": "moonlit-2026",
            "confirm": "moonlit-2026",
        })

        self.assertRedirects(response, reverse("game:splash"))
        user = User.objects.get(username="lin@example.com")
        self.assertEqual(user.first_name, "Lin Yue")
        player = user.player
        self.assertIsNone(player.terms_accepted_at)
        self.assertEqual(player.spirit_stones, wallet.STARTING_STONES)
        self.assertIn("_auth_user_id", self.client.session)

        self.assertRedirects(self.client.get(reverse("game:menu")), reverse("game:splash"))

    def test_registration_rejects_a_duplicate_email(self):
        self.make_player()

        response = self.client.post(reverse("game:register"), {
            "name": "Someone Else",
            "email": "cultivator@example.com",
            "password": "moonlit-2026",
            "confirm": "moonlit-2026",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_login_rejects_a_bad_password(self):
        self.make_player()

        response = self.client.post(reverse("game:sign_in"), {
            "email": "cultivator@example.com",
            "password": "wrong-password",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Email or password is incorrect.")

    def test_login_redirects_into_the_sanctum_when_terms_are_accepted(self):
        self.make_player()

        response = self.client.post(reverse("game:sign_in"), {
            "email": "cultivator@example.com",
            "password": self.password,
        })

        self.assertRedirects(response, reverse("game:menu"))

    def test_login_redirects_to_the_terms_gate_when_not_yet_accepted(self):
        self.make_player(accepted=False)

        response = self.client.post(reverse("game:sign_in"), {
            "email": "cultivator@example.com",
            "password": self.password,
        })

        self.assertRedirects(response, reverse("game:splash"))
        self.assertRedirects(self.client.get(reverse("game:menu")), reverse("game:splash"))

    def test_accepting_terms_records_the_timestamp_and_opens_the_sanctum(self):
        self.make_player(accepted=False)
        self.client.force_login(self.user)

        response = self.client.post(reverse("game:accept_terms"))

        self.assertRedirects(response, reverse("game:menu"))
        self.player.refresh_from_db()
        self.assertIsNotNone(self.player.terms_accepted_at)

    def test_signing_out_clears_the_session(self):
        self.make_player()
        self.client.force_login(self.user)

        response = self.client.post(reverse("game:sign_out"))

        self.assertRedirects(response, reverse("game:splash"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_spin_api_requires_authentication_and_accepted_terms(self):
        anonymous = self.client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 10}),
            content_type="application/json",
        )
        self.assertEqual(anonymous.status_code, 401)

        self.make_player(accepted=False)
        self.client.force_login(self.user)
        locked = self.client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 10}),
            content_type="application/json",
        )
        self.assertEqual(locked.status_code, 403)

class PaymentFlowTests(WalletMixin, TestCase):
    def setUp(self):
        self.make_player()
        self.client.force_login(self.user)

    def test_top_up_page_offers_the_processing_sheet(self):
        page = self.client.get(reverse("game:topup"))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'id="payOverlay"')
        self.assertContains(page, "Contacting")
        self.assertNotContains(page, "Prototype build")

    def test_top_up_credits_the_ring_and_writes_the_ledger(self):
        response = self.client.post(reverse("game:topup_submit"), {
            "amount": "500",
            "method": "GCash",
            "account": "09171234567",
        })

        self.assertRedirects(response, reverse("game:ring"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, Decimal("5500.00"))

        txn = Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.TOPUP).get()
        self.assertEqual(txn.amount, Decimal("500.00"))
        self.assertEqual(txn.status, Transaction.Status.DONE)
        self.assertIn("4567", txn.note)

    def test_top_up_requires_the_paying_account(self):
        response = self.client.post(reverse("game:topup_submit"), {
            "amount": "500",
            "method": "GCash",
            "account": "",
        })

        self.assertRedirects(response, reverse("game:topup"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, wallet.STARTING_STONES)
        self.assertFalse(Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.TOPUP).exists())

    def test_top_up_masks_a_formatted_account(self):
        self.client.post(reverse("game:topup_submit"), {
            "amount": "500",
            "method": "Bank Transfer",
            "account": "0917 123 4567",
        })

        txn = Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.TOPUP).get()
        self.assertIn("•••• 4567", txn.note)

    def test_top_up_rejects_an_amount_below_the_minimum(self):
        response = self.client.post(reverse("game:topup_submit"), {
            "amount": "50",
            "method": "GCash",
            "account": "09171234567",
        })

        self.assertRedirects(response, reverse("game:topup"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, wallet.STARTING_STONES)
        self.assertFalse(Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.TOPUP).exists())

    def test_cashout_debits_the_ring_and_queues_a_pending_payout(self):
        response = self.client.post(reverse("game:cashout_submit"), {
            "amount": "200",
            "method": "Maya",
            "account_name": "Test Cultivator",
            "account": "09179876543",
        })

        self.assertRedirects(response, reverse("game:ring"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, Decimal("4800.00"))

        txn = Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.CASHOUT).get()
        self.assertEqual(txn.status, Transaction.Status.PENDING)
        self.assertEqual(txn.amount, Decimal("200.00"))
        self.assertIn("Maya", txn.note)
        self.assertIn("6543", txn.note)

    def test_cashout_requires_a_verified_destination(self):
        response = self.client.post(reverse("game:cashout_submit"), {
            "amount": "200",
            "method": "Maya",
            "account_name": "",
            "account": "",
        })

        self.assertRedirects(response, reverse("game:ring"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, wallet.STARTING_STONES)
        self.assertFalse(Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.CASHOUT).exists())

    def test_cashout_cannot_exceed_the_balance(self):
        response = self.client.post(reverse("game:cashout_submit"), {
            "amount": "99999",
            "method": "GCash",
            "account_name": "Test Cultivator",
            "account": "09179876543",
        })

        self.assertRedirects(response, reverse("game:ring"))
        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, wallet.STARTING_STONES)

class SpinFlowTests(WalletMixin, TestCase):
    def setUp(self):
        self.make_player()
        self.client.force_login(self.user)

    @staticmethod
    def feature_result():
        return {
            "base": {
                "total": 1.0,
                "steps": [{
                    "grid": ["spirit_leaf"] * engine.CELLS,
                    "cells": list(range(8)),
                    "wins": [{"key": "spirit_leaf", "name": "Spirit Leaf",
                              "count": 8, "tier": engine.PAY_TIER_8, "mult": 2.5}],
                    "mult": 1.0,
                    "payout": 1.0,
                }],
                "initial_grid": ["spirit_leaf"] * engine.CELLS,
                "final_grid": ["jade_bamboo"] * engine.CELLS,
                "scatters": 4,
                "cascades": 1,
            },
            "feature": {
                "count": 4,
                "granted": 10,
                "played": 10,
                "triggerPay": 2.0,
                "total": 12.0,
                "bestMult": 3.0,
                "spins": [{"payout": 10.0, "cascades": 2, "mult": 3.0}],
            },
            "total": 13.0,
            "win": True,
        }

    @patch("game.engine.spin")
    def test_spin_credits_feature_once_and_persists_slot_summary(self, mocked_spin):
        mocked_spin.return_value = self.feature_result()
        response = self.client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 10}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["payout"], "13.00")
        self.assertEqual(payload["grid"], ["jade_bamboo"] * engine.CELLS)

        self.player.refresh_from_db()
        self.assertEqual(self.player.spirit_stones, Decimal("5003.00"))

        round_record = GameRound.objects.get(player=self.player)
        self.assertEqual(round_record.cascade_count, 3)
        self.assertEqual(round_record.free_spins_won, 10)
        self.assertEqual(round_record.feature_outcome["trigger_count"], 4)
        self.assertEqual(round_record.feature_outcome["played"], 10)

        ledger_net = sum(
            row.amount if row.kind in (Transaction.Kind.WIN, Transaction.Kind.BONUS)
            else -row.amount if row.kind == Transaction.Kind.STAKE
            else Decimal("0")
            for row in Transaction.objects.filter(player=self.player)
        )
        self.assertEqual(ledger_net, self.player.spirit_stones - Decimal("5000.00"))
        self.assertEqual(
            Transaction.objects.filter(player=self.player, kind=Transaction.Kind.BONUS)
            .get().amount,
            Decimal("2.00"),
        )

    @patch("game.engine.spin")
    def test_slot_page_provides_working_csrf_token(self, mocked_spin):
        mocked_spin.return_value = self.feature_result()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        page = client.get(reverse("game:slot", args=["green-lotus"]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Auto-roll limit")
        self.assertContains(page, 'id="eventAlert"')
        self.assertContains(page, "10&ndash;500 SS")
        self.assertNotContains(page, "net-positive est.")
        match = re.search(rb'<meta name="csrf-token" content="([^"]+)"', page.content)
        self.assertIsNotNone(match)
        response = client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 10}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=match.group(1).decode(),
        )
        self.assertEqual(response.status_code, 200)

    def test_stake_over_balance_is_rejected_without_writing_a_round(self):
        response = self.client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 6000}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(GameRound.objects.count(), 0)
        self.assertFalse(Transaction.objects.filter(
            player=self.player, kind=Transaction.Kind.STAKE).exists())

    @patch("game.engine.spin")
    def test_non_winning_spin_returns_its_actual_grid(self, mocked_spin):
        mocked_spin.return_value = {
            "base": {
                "total": 0.0,
                "steps": [],
                "initial_grid": ["dao_emblem"] + ["phoenix_feather"] * (engine.CELLS - 1),
                "final_grid": ["dao_emblem"] + ["phoenix_feather"] * (engine.CELLS - 1),
                "scatters": 1,
                "cascades": 0,
            },
            "feature": None,
            "total": 0.0,
            "win": False,
        }
        response = self.client.post(
            reverse("game:spin"),
            data=json.dumps({"mode": "green-lotus", "stake": 10}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["grid"][0], "dao_emblem")
        self.assertEqual(response.json()["grid"][1], "phoenix_feather")

    def test_non_object_and_non_finite_stakes_are_rejected(self):
        endpoint = reverse("game:spin")
        for body in (b"[]", b'{"mode":"green-lotus","stake":"NaN"}'):
            with self.subTest(body=body):
                response = self.client.post(
                    endpoint, data=body, content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()["ok"])

    @override_settings(BETA_TOOLS=True)
    def test_forced_spin_plays_the_requested_symbol(self):
        response = self.client.post(
            reverse("game:spin"),
            data=json.dumps({
                "mode": "green-lotus",
                "stake": 10,
                "force": {"symbol": "spirit_leaf", "count": 8},
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["forced"])
        self.assertEqual(payload["steps"][0]["grid"].count("spirit_leaf"), 8)
        self.assertIn(
            "(test)",
            Transaction.objects.filter(
                player=self.player, kind=Transaction.Kind.STAKE).get().note,
        )

    @override_settings(BETA_TOOLS=False)
    def test_forced_spin_is_refused_when_beta_tools_are_off(self):
        response = self.client.post(
            reverse("game:spin"),
            data=json.dumps({
                "mode": "green-lotus",
                "stake": 10,
                "force": {"symbol": "spirit_leaf", "count": 8},
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(GameRound.objects.count(), 0)

class TableAssetTests(WalletMixin, TestCase):
    def setUp(self):
        self.make_player()

    def test_every_table_resolves_its_art_plaque_and_loop(self):
        for mode in engine.MODES:
            for url in (mode.art, mode.button, mode.music):
                path = url.removeprefix(settings.STATIC_URL)
                with self.subTest(mode=mode.slug, asset=path):
                    self.assertIsNotNone(finders.find(path))

    def test_trials_page_links_each_table_plaque(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("game:modes"))

        self.assertEqual(page.status_code, 200)
        for mode in engine.MODES:
            with self.subTest(mode=mode.slug):
                self.assertContains(page, mode.art)
                self.assertContains(page, mode.button)

    def test_slot_page_uses_the_table_art_and_loop(self):
        self.client.force_login(self.user)
        mode = engine.MODES[0]
        page = self.client.get(reverse("game:slot", args=[mode.slug]))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, mode.art)
        self.assertContains(page, mode.music)
        self.assertContains(page, "data-music")

    def test_splash_omits_the_dock_when_the_landing_track_is_missing(self):
        with patch("game.views.access.finders.find", return_value=None):
            page = self.client.get(reverse("game:splash"))

        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "data-music-audio")

    def test_splash_includes_the_dock_when_the_landing_track_exists(self):
        with patch("game.views.access.finders.find", return_value="game/audio/landing_page.mp3"):
            page = self.client.get(reverse("game:splash"))

        self.assertContains(page, "data-music-audio")
        self.assertContains(page, settings.STATIC_URL + "game/audio/landing_page.mp3")

    def test_splash_serves_the_full_terms_and_account_access(self):
        page = self.client.get(reverse("game:splash"))

        self.assertContains(page, "Terms of Service &amp; Disclaimer")
        self.assertContains(page, "PAGCOR")
        self.assertContains(page, "Data Privacy Act")
        self.assertContains(page, 'id="authOverlay"')
        self.assertContains(page, 'id="tosOverlay"')
        self.assertNotContains(page, "Prototype build")
        self.assertNotContains(page, "social-casino")
        self.assertNotContains(page, "no real money")
