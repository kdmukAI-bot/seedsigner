"""PROTOTYPE: P2MR flows. Needs the prototype's `p2mr` package and its desktop library."""
import pytest

pytest.importorskip("p2mr")

from base import FlowTest, FlowStep
from embit.psbt import PSBT
from embit.script import Script
from embit.transaction import Transaction, TransactionInput, TransactionOutput

from p2mr import native, transaction
from p2mr.wallet import BRANCH__CHANGE, BRANCH__RECEIVE, SIGNATURE_TYPE__P521, SIGNATURE_TYPE__SHRINCS, P2MRWallet
from seedsigner.models.seed import Seed
from seedsigner.models.settings import SettingsConstants
from seedsigner.views import p2mr_views, psbt_views, scan_views, seed_views
from seedsigner.views.view import MainMenuView, OptionDisabledView, RET_CODE__BACK_BUTTON

MNEMONIC = ["abandon"] * 11 + ["about"]
OTHER_MNEMONIC = ["zoo"] * 11 + ["wrong"]
SHRINCS, P521 = 0, 1  # indexes into P2MRAddress.leaves



class TestP2MRFlows(FlowTest):
    def setup_method(self):
        super().setup_method()
        self.seed = Seed(MNEMONIC)
        self.wallet = P2MRWallet(self.seed.seed_bytes)
        self.address = self.wallet.get(BRANCH__RECEIVE, 0)


    def load_seed(self, mnemonic=None):
        self.controller.storage.set_pending_seed(Seed(mnemonic or MNEMONIC))
        self.controller.storage.finalize_pending_seed()


    def make_psbt(self, fee=1605, leaves=(SHRINCS, P521), change=((BRANCH__CHANGE, 0),)):
        """change has the (branch, index) of each address that gets an equal part of it."""
        vout = [TransactionOutput(150_000 if change else 200_000 - fee, Script(b"\x00\x14" + b"\x07" * 20))]
        for number in change:
            vout.append(TransactionOutput((50_000 - fee) // len(change), self.wallet.get(*number).script_pubkey))
        psbt = PSBT(Transaction(version=2, vin=[TransactionInput(b"\x01" * 32, 0)], vout=vout, locktime=0))
        psbt.inputs[0].witness_utxo = TransactionOutput(200_000, self.address.script_pubkey)
        psbt.inputs[0].unknown = dict(
            (transaction.PSBT_LEAF_SCRIPT_PREFIX + self.address.leaves[i].control_block, self.address.leaves[i].script)
            for i in leaves
        )
        for output, (branch, index) in zip(psbt.outputs[1:], change):
            output.unknown = {transaction.PSBT_ADDRESS_NUMBER: bytes([branch]) + index.to_bytes(4, "little")}
        return psbt


    def add_op_return(self, psbt, script, value=0):
        from embit.psbt import OutputScope
        psbt.outputs.append(OutputScope(vout=TransactionOutput(value, Script(script))))
        return psbt


    def scan(self, psbt):
        """Stands in for the camera: base64 reaches the same routing as an animated QR."""
        from binascii import b2a_base64
        return lambda view: view.decoder.add_data(b2a_base64(psbt.serialize()).decode().strip())


    def review_steps(self):
        return [
            FlowStep(p2mr_views.P2MROverviewView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRMathView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRAddressDetailsView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRChangeDetailsView, screen_return_value=0),
        ]


    def assert_signed(self, psbt, leaf_index):
        """The signed psbt is gone from the Controller by the end, so this runs before that."""
        leaf = self.address.leaves[leaf_index]
        msg = transaction.P2MRTransaction(psbt, self.wallet, "test").sighash(0, leaf.signature_type)

        def check(view):
            (key, sig), = self.controller.psbt.inputs[0].unknown.items()
            assert key == transaction.PSBT_SIGNATURE_PREFIX + leaf.key + leaf.hash
            if leaf.signature_type == SIGNATURE_TYPE__SHRINCS:
                assert native.shrincs_verify(self.address.shrincs_pubkey, msg, sig[:-1], b"")
            else:
                assert native.p521_verify(self.address.p521_pubkey, msg, sig)
            self.checked = True
        return check


    def test_on_by_default(self):
        """The experimental build needs no setup. The other tests here rely on it too."""
        assert p2mr_views.is_p2mr_available(self.settings)


    def test_one_type_offered(self):
        for leaf_index, fee in ((SHRINCS, 1605), (P521, 198)):
            self.setup_method()
            self.load_seed()
            psbt = self.make_psbt(fee=fee, leaves=(leaf_index,))
            self.checked = False
            self.run_sequence(
                [
                    FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                    FlowStep(scan_views.ScanView, before_run=self.scan(psbt)),
                    FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
                ]
                + self.review_steps()
                + [
                    FlowStep(p2mr_views.P2MRFinalizeView, button_data_selection=p2mr_views.P2MRFinalizeView.APPROVE),
                    FlowStep(p2mr_views.P2MRSignView, is_redirect=True),
                    FlowStep(psbt_views.PSBTSignedQRDisplayView, before_run=self.assert_signed(psbt, leaf_index)),
                    FlowStep(MainMenuView),
                ]
            )
            assert self.checked


    def test_both_types_offered(self):
        for leaf_index, button in (
            (SHRINCS, p2mr_views.P2MRFinalizeView.SIGN_SHRINCS),
            (P521, p2mr_views.P2MRFinalizeView.SIGN_P521),
        ):
            self.setup_method()
            self.load_seed()
            psbt = self.make_psbt()
            self.checked = False
            self.run_sequence(
                [
                    FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                    FlowStep(scan_views.ScanView, before_run=self.scan(psbt)),
                    FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
                ]
                + self.review_steps()
                + [
                    FlowStep(p2mr_views.P2MRFinalizeView, button_data_selection=button),
                    FlowStep(p2mr_views.P2MRSignView, is_redirect=True),
                    FlowStep(psbt_views.PSBTSignedQRDisplayView, before_run=self.assert_signed(psbt, leaf_index)),
                    FlowStep(MainMenuView),
                ]
            )
            assert self.checked


    def test_signing_progress(self):
        """A progress bar for SHRINCS, one percent at a time. P-521 is too quick for one, or
        for a spinner: it gets a still screen."""
        from seedsigner.gui import lvgl_screen_runner
        for button, text, start, animate, updates in (
            (p2mr_views.P2MRFinalizeView.SIGN_SHRINCS, "Signing with SHRINCS...", 0, True, list(range(1, 101))),
            (p2mr_views.P2MRFinalizeView.SIGN_P521, "Signing with P-521...", None, False, []),
        ):
            self.setup_method()
            self.load_seed()
            lvgl_screen_runner.set_loading_screen_progress.reset_mock()
            self.run_sequence(
                [
                    FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                    FlowStep(scan_views.ScanView, before_run=self.scan(self.make_psbt())),
                    FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
                ]
                + self.review_steps()
                + [
                    FlowStep(p2mr_views.P2MRFinalizeView, button_data_selection=button),
                    FlowStep(p2mr_views.P2MRSignView, is_redirect=True),
                    FlowStep(psbt_views.PSBTSignedQRDisplayView),
                ]
            )
            lvgl_screen_runner.run_loading_screen.assert_called_with(text, progress=start, animate=animate)
            assert [c.args[0] for c in lvgl_screen_runner.set_loading_screen_progress.call_args_list] == updates


    def test_change_screens(self):
        """One for each change output, with the kind and number of its address."""
        self.load_seed()
        labels = []

        def record(view):
            run_screen = view.run_screen

            def recorder(name, **kwargs):
                labels.append((kwargs["address_type_label"], kwargs["address"]))
                return run_screen(name, **kwargs)
            view.run_screen = recorder

        numbers = ((BRANCH__CHANGE, 7), (BRANCH__RECEIVE, 0))
        self.run_sequence(
            [
                FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                FlowStep(scan_views.ScanView, before_run=self.scan(self.make_psbt(change=numbers))),
                FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
            ]
            + self.review_steps()[:-1]
            + [
                FlowStep(p2mr_views.P2MRChangeDetailsView, before_run=record, screen_return_value=0),
                FlowStep(p2mr_views.P2MRChangeDetailsView, before_run=record, screen_return_value=0),
                FlowStep(p2mr_views.P2MRFinalizeView),
            ]
        )
        assert labels == [
            ("change address #7", self.wallet.get(*numbers[0]).encode("test")),
            ("receive address #0", self.address.encode("test")),
        ]


    def test_op_return(self):
        """All of the message, on the app's own OP_RETURN screen, and the same one as in the psbt."""
        long_text = "Chancellor on brink of second bailout for banks, and then of a third bailout too"
        for script, change, expected in (
            (b"\x6a\x05Hello", ((BRANCH__CHANGE, 0),), dict(text="Hello")),
            (b"\x6a\x4c\x50" + long_text.encode(), (), dict(text=long_text)),
            (b"\x6a\x02\xff\xfe", ((BRANCH__CHANGE, 0),), dict(hex="fffe", hex_label="raw hex data")),
        ):
            self.setup_method()
            self.load_seed()
            shown = []

            def record(view):
                run_screen = view.run_screen

                def recorder(name, **kwargs):
                    shown.append((name, kwargs))
                    return run_screen(name, **kwargs)
                view.run_screen = recorder

            OpReturn, Finalize = p2mr_views.P2MROpReturnView, p2mr_views.P2MRFinalizeView
            psbt = self.add_op_return(self.make_psbt(change=change), script)
            steps = self.review_steps()
            if not change:
                steps[1:] = [FlowStep(p2mr_views.P2MRNoChangeWarningView, screen_return_value=0)] + steps[1:-1]
            steps[0].before_run = record
            last_details = p2mr_views.P2MRChangeDetailsView if change else p2mr_views.P2MRAddressDetailsView
            self.run_sequence(
                [
                    FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                    FlowStep(scan_views.ScanView, before_run=self.scan(psbt)),
                    FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
                ]
                + steps
                + [
                    FlowStep(OpReturn, screen_return_value=RET_CODE__BACK_BUTTON),
                    FlowStep(last_details, screen_return_value=0),
                    FlowStep(OpReturn, before_run=record, screen_return_value=0),
                    FlowStep(Finalize, button_data_selection=Finalize.SIGN_P521),
                    FlowStep(p2mr_views.P2MRSignView, is_redirect=True),
                    FlowStep(psbt_views.PSBTSignedQRDisplayView),
                ]
            )
            (overview, overview_args), (name, args) = shown
            assert overview == "psbt_overview_screen" and overview_args["has_op_return"]
            assert name == "psbt_op_return_screen"
            assert dict((k, args[k]) for k in ("text", "hex", "hex_label") if k in args) == expected


    def test_loading_screen_only_for_new_keys(self):
        from seedsigner.gui import lvgl_screen_runner
        self.load_seed()
        seed = self.controller.storage.seeds[0]
        lvgl_screen_runner.run_loading_screen.reset_mock()
        for _ in range(2):
            p2mr_views.get_wallet(seed).export()
            lvgl_screen_runner.run_loading_screen.assert_called_once_with("Deriving keys...")


    def test_low_fee_warning(self):
        """A fee that P-521 could use, but too low for SHRINCS."""
        self.load_seed()
        Finalize, LowFee = p2mr_views.P2MRFinalizeView, p2mr_views.P2MRLowFeeView
        self.run_sequence(
            [
                FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                FlowStep(scan_views.ScanView, before_run=self.scan(self.make_psbt(fee=150))),
                FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
            ]
            + self.review_steps()
            + [
                FlowStep(Finalize, button_data_selection=Finalize.SIGN_SHRINCS),
                FlowStep(LowFee, button_data_selection=LowFee.GO_BACK),
                FlowStep(Finalize, button_data_selection=Finalize.SIGN_P521),
                FlowStep(p2mr_views.P2MRSignView, is_redirect=True),
                FlowStep(psbt_views.PSBTSignedQRDisplayView),
            ]
        )


    def test_seed_loaded_after_the_scan(self):
        def scan_seed(view):
            view.decoder.add_data("0000" * 11 + "0003")

        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
            FlowStep(scan_views.ScanView, before_run=self.scan(self.make_psbt())),
            FlowStep(p2mr_views.P2MRSelectSeedView, button_data_selection=p2mr_views.P2MRSelectSeedView.SCAN_SEED),
            FlowStep(scan_views.ScanSeedQRView, before_run=scan_seed),
            FlowStep(seed_views.SeedFinalizeView, button_data_selection=seed_views.SeedFinalizeView.FINALIZE),
            FlowStep(seed_views.SeedOptionsView, is_redirect=True),
            FlowStep(p2mr_views.P2MROverviewView),
        ])


    def test_scan_from_the_seeds_own_menu(self):
        self.load_seed()
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SEEDS),
            FlowStep(seed_views.SeedsMenuView, screen_return_value=0),
            FlowStep(seed_views.SeedOptionsView, button_data_selection=seed_views.SeedOptionsView.SCAN_PSBT),
            FlowStep(scan_views.ScanPSBTView, before_run=self.scan(self.make_psbt(change=()))),
            FlowStep(p2mr_views.P2MRSelectSeedView, is_redirect=True),
            FlowStep(p2mr_views.P2MROverviewView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRNoChangeWarningView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRMathView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRAddressDetailsView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRFinalizeView),
        ])


    def test_wrong_seed(self):
        self.load_seed(OTHER_MNEMONIC)
        self.load_seed()
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
            FlowStep(scan_views.ScanView, before_run=self.scan(self.make_psbt())),
            FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
            FlowStep(p2mr_views.P2MROverviewView, is_redirect=True),
            FlowStep(p2mr_views.P2MRWrongSeedView, screen_return_value=0),
            FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=1),
            FlowStep(p2mr_views.P2MROverviewView),
        ])


    def test_refusals(self):
        psbt = self.make_psbt()
        other = P2MRWallet(Seed(OTHER_MNEMONIC).seed_bytes).get(BRANCH__RECEIVE, 0)
        key = transaction.PSBT_LEAF_SCRIPT_PREFIX + self.address.leaves[0].control_block
        psbt.inputs[0].unknown[key] = other.leaves[0].script
        false_change = self.make_psbt()
        false_change.outputs[1].script_pubkey = other.script_pubkey
        # An OP_RETURN that burns coins
        op_return = self.add_op_return(self.make_psbt(), b"\x6a\x02hi", value=1000)

        for bad_psbt, error in ((psbt, "suspicious"), (false_change, "change"), (op_return, "unsupported")):
            self.setup_method()
            self.load_seed()

            def check(view):
                assert view.error == error

            self.run_sequence([
                FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
                FlowStep(scan_views.ScanView, before_run=self.scan(bad_psbt)),
                FlowStep(p2mr_views.P2MRSelectSeedView, screen_return_value=0),
                FlowStep(p2mr_views.P2MROverviewView, is_redirect=True),
                FlowStep(p2mr_views.P2MRErrorView, before_run=check, screen_return_value=0),
                FlowStep(MainMenuView),
            ])


    def test_disabled_or_on_mainnet(self):
        psbt = self.make_psbt()
        self.settings.set_value(SettingsConstants.SETTING__P2MR, SettingsConstants.OPTION__DISABLED)
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
            FlowStep(scan_views.ScanView, before_run=self.scan(psbt)),
            FlowStep(p2mr_views.P2MRSelectSeedView, is_redirect=True),
            FlowStep(OptionDisabledView),
        ])
        self.settings.set_value(SettingsConstants.SETTING__P2MR, SettingsConstants.OPTION__ENABLED)
        self.settings.set_value(SettingsConstants.SETTING__NETWORK, SettingsConstants.MAINNET)
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SCAN),
            FlowStep(scan_views.ScanView, before_run=self.scan(psbt)),
            FlowStep(p2mr_views.P2MRSelectSeedView, is_redirect=True),
            FlowStep(p2mr_views.P2MRErrorView),
        ])


    def test_wallet_export(self):
        self.load_seed()
        Options, Wallet = seed_views.SeedOptionsView, p2mr_views.P2MRWalletView
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.SEEDS),
            FlowStep(seed_views.SeedsMenuView, screen_return_value=0),
            FlowStep(Options, button_data_selection=Options.P2MR_WALLET),
            FlowStep(Wallet, button_data_selection=Wallet.EXPORT),
            FlowStep(p2mr_views.P2MRExportWalletView),
            FlowStep(Wallet, button_data_selection=Wallet.ADDRESS),
            FlowStep(p2mr_views.P2MRAddressView, screen_return_value=0),
            FlowStep(Wallet, screen_return_value=RET_CODE__BACK_BUTTON),
            FlowStep(Options),
        ])


    def test_fee_rate_format(self):
        for fee, expected in ((1605, "1.0 sat/vB"), (150, "0.09 sat/vB"), (3210, "2.0 sat/vB")):
            tx = transaction.P2MRTransaction(self.make_psbt(fee=fee), self.wallet, "test")
            assert p2mr_views.format_fee_rate(tx, SIGNATURE_TYPE__SHRINCS) == expected
        tx = transaction.P2MRTransaction(self.make_psbt(), self.wallet, "test")
        assert p2mr_views.format_fee_rate(tx, SIGNATURE_TYPE__P521) == "8.6 sat/vB"
