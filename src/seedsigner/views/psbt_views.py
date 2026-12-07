import logging

from seedsigner.compat.l10n import gettext as _
from seedsigner.compat.l10n import ngettext

from seedsigner.models.psbt_parser import (PSBTChangeDerivationPathError,
    PSBTExtraneousInputScriptError, PSBTInputAmountVerificationError,
    PSBTInputOwnershipClaimError, PSBTInputOwnershipContradictionError,
    PSBTInputScriptMismatchError, PSBTMalformedOpReturnError, PSBTMissingInputScriptError,
    PSBTMissingInputUtxoError, PSBTMixedDerivationPathTypesError, PSBTNegativeFeeError,
    PSBTOutputOwnershipClaimError, PSBTOutputOwnershipContradictionError, PSBTParser,
    PSBTSeedCannotSignError, PSBTSurplusDerivationPathsError,
    PSBTUnsortedMultisigKeysError, PSBTUnsupportedDerivationPathError,
    PSBTUnsupportedScriptPathError, PSBTUnverifiableMixedInputBasePathsError)
from seedsigner.models.settings import SettingsConstants
from seedsigner.gui.constants import FontAwesomeIconConstants, GUIConstants, SeedSignerIconConstants, StatusType
from seedsigner.views.view import (BackStackView, ButtonOption, Destination, MainMenuView,
    RET_CODE__BACK_BUTTON, View)

logger = logging.getLogger(__name__)



class PSBTSelectSeedView(View):
    SCAN_SEED = ButtonOption("Scan a seed", SeedSignerIconConstants.QRCODE)
    TYPE_12WORD = ButtonOption("Enter 12-word seed", FontAwesomeIconConstants.KEYBOARD)
    TYPE_24WORD = ButtonOption("Enter 24-word seed", FontAwesomeIconConstants.KEYBOARD)
    TYPE_ELECTRUM = ButtonOption("Enter Electrum seed", FontAwesomeIconConstants.KEYBOARD)


    def run(self):
        from seedsigner.controller import Controller
        # Note: we can't just autoroute to the PSBT Overview because we might have a
        # multisig where we want to sign with more than one key on this device.
        if not self.controller.psbt:
            # Shouldn't be able to get here
            raise Exception("No transaction currently loaded")

        if self.controller.psbt_seed:
             if PSBTParser.has_matching_input_fingerprint(psbt=self.controller.psbt, seed=self.controller.psbt_seed, network=self.settings.get_value(SettingsConstants.SETTING__NETWORK)):
                 # skip the seed prompt if a seed was previously selected and has matching input fingerprint
                 return Destination(PSBTOverviewView)

        seeds = self.controller.storage.seeds
        button_data = []
        for seed in seeds:
            button_str = seed.get_fingerprint(self.settings.get_value(SettingsConstants.SETTING__NETWORK))
            if not PSBTParser.has_matching_input_fingerprint(psbt=self.controller.psbt, seed=seed, network=self.settings.get_value(SettingsConstants.SETTING__NETWORK)):
                # Doesn't look like this seed can sign the current PSBT
                # TRANSLATOR_NOTE: Inserts fingerprint w/"?" to indicate that this seed can't sign the current PSBT
                button_str = _("{} (?)").format(button_str)

            button_data.append(ButtonOption(button_str, SeedSignerIconConstants.FINGERPRINT))

        button_data.append(self.SCAN_SEED)
        button_data.append(self.TYPE_12WORD)
        button_data.append(self.TYPE_24WORD)
        if self.settings.get_value(SettingsConstants.SETTING__ELECTRUM_SEEDS) == SettingsConstants.OPTION__ENABLED:
            button_data.append(self.TYPE_ELECTRUM)

        selected_menu_num = self.run_button_list_screen(
            title=_("Select Signer"),
            is_button_text_centered=False,
            button_data=button_data
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        if len(seeds) > 0 and selected_menu_num < len(seeds):
            # User selected one of the n seeds
            self.controller.psbt_seed = seeds[selected_menu_num]
            return Destination(PSBTOverviewView)
        
        # The remaining flows are a sub-flow; resume PSBT flow once the seed is loaded.
        self.controller.resume_main_flow = Controller.FLOW__PSBT

        if button_data[selected_menu_num] == self.SCAN_SEED:
            from seedsigner.views.scan_views import ScanSeedQRView
            return Destination(ScanSeedQRView)

        elif button_data[selected_menu_num] in [self.TYPE_12WORD, self.TYPE_24WORD]:
            from seedsigner.views.seed_views import SeedMnemonicEntryView
            if button_data[selected_menu_num] == self.TYPE_12WORD:
                self.controller.storage.init_pending_mnemonic(num_words=12)
            else:
                self.controller.storage.init_pending_mnemonic(num_words=24)
            return Destination(SeedMnemonicEntryView)

        elif button_data[selected_menu_num] == self.TYPE_ELECTRUM:
            from seedsigner.views.seed_views import SeedElectrumMnemonicStartView
            return Destination(SeedElectrumMnemonicStartView)



class PSBTOverviewView(View):
    def __init__(self):
        super().__init__()

        if not self.controller.psbt_parser or self.controller.psbt_parser.seed != self.controller.psbt_seed:
            # The PSBTParser takes a while to read the PSBT. Show the loading spinner while
            # we wait; fire-and-forget — the next screen's run_screen tears it down (an error
            # redirect's run_status_screen also does the teardown).
            from seedsigner.gui.lvgl_screen_runner import run_loading_screen
            run_loading_screen(_("Parsing PSBT..."))

            try:
                self.controller.psbt_parser = PSBTParser(
                    self.controller.psbt,
                    seed=self.controller.psbt_seed,
                    network=self.settings.get_value(SettingsConstants.SETTING__NETWORK)
                )

            except PSBTInputOwnershipClaimError:
                self.set_redirect(Destination(PSBTInputOwnershipClaimFailedView, clear_history=True))
                return

            except PSBTOutputOwnershipClaimError:
                self.set_redirect(Destination(PSBTOutputOwnershipClaimFailedView, clear_history=True))
                return

            except PSBTSurplusDerivationPathsError:
                self.set_redirect(Destination(PSBTSurplusDerivationPathsView, clear_history=True))
                return

            except PSBTMixedDerivationPathTypesError:
                self.set_redirect(Destination(PSBTMixedDerivationPathTypesView, clear_history=True))
                return

            except PSBTMalformedOpReturnError:
                self.set_redirect(Destination(PSBTMalformedOpReturnView, clear_history=True))
                return

            except PSBTUnsupportedDerivationPathError:
                self.set_redirect(Destination(PSBTUnsupportedDerivationPathView, clear_history=True))
                return

            except PSBTMissingInputScriptError:
                self.set_redirect(Destination(PSBTMissingInputScriptView, clear_history=True))
                return

            except PSBTInputScriptMismatchError:
                self.set_redirect(Destination(PSBTInputScriptMismatchView, clear_history=True))
                return

            except PSBTExtraneousInputScriptError:
                self.set_redirect(Destination(PSBTExtraneousInputScriptView, clear_history=True))
                return

            except PSBTOutputOwnershipContradictionError:
                self.set_redirect(Destination(PSBTOutputOwnershipContradictionView, clear_history=True))
                return

            except PSBTInputOwnershipContradictionError:
                self.set_redirect(Destination(PSBTInputOwnershipContradictionView, clear_history=True))
                return

            except PSBTUnsupportedScriptPathError:
                self.set_redirect(Destination(PSBTUnsupportedScriptPathView, clear_history=True))
                return

            except PSBTNegativeFeeError:
                self.set_redirect(Destination(PSBTNegativeFeeView, clear_history=True))
                return

            except PSBTChangeDerivationPathError as e:
                self.set_redirect(Destination(
                    PSBTUnexpectedChangeDerivationPathView,
                    view_args=dict(derivation_path=e.derivation_path),
                    clear_history=True,
                ))
                return

            except PSBTUnverifiableMixedInputBasePathsError:
                self.set_redirect(Destination(PSBTUnverifiableMixedInputBasePathsView, clear_history=True))
                return

            except PSBTUnsortedMultisigKeysError:
                self.set_redirect(Destination(PSBTUnsortedMultisigKeysView, clear_history=True))
                return

            except PSBTSeedCannotSignError:
                # Not a suspicious psbt, just the wrong seed for it. Send the user back to
                # pick another rather than clearing the flow.
                self.controller.psbt_parser = None
                self.controller.psbt_seed = None
                self.set_redirect(Destination(PSBTSeedCannotSignView))
                return

            except PSBTMissingInputUtxoError:
                self.set_redirect(Destination(PSBTMissingInputUtxoView, clear_history=True))
                return

            except PSBTInputAmountVerificationError as e:
                logger.error("PSBT input amount verification failed: %s", e)
                self.set_redirect(Destination(PSBTInputAmountVerificationFailedView, clear_history=True))
                return


    def run(self):
        from seedsigner.gui.lvgl_config import btc_amount_from_sats

        # Warm the UR encode chain in the background while the user reviews the tx.
        from seedsigner.models.threads import ModulePreloadThread
        ModulePreloadThread('seedsigner.models.encode_qr').start()

        psbt_parser = self.controller.psbt_parser

        change_data = psbt_parser.change_data
        num_change_outputs = 0
        num_self_transfer_outputs = 0
        for change_output in change_data:
            if PSBTParser.is_change_branch(change_output["verified_derivation_path"]):
                num_change_outputs += 1
            else:
                num_self_transfer_outputs += 1

        # Headline amount: the spend on a normal send, change on a self-transfer,
        # burned sats on a pure OP_RETURN burn, or fee on a fee-only spend.
        if psbt_parser.destination_addresses:
            headline_sats = psbt_parser.spend_amount
        elif psbt_parser.change_amount > 0:
            headline_sats = psbt_parser.change_amount
        elif psbt_parser.burn_amount > 0:
            headline_sats = psbt_parser.burn_amount
        else:
            headline_sats = psbt_parser.fee_amount

        warning_mark = " (!)"
        fee_label = _("fee") + warning_mark if psbt_parser.is_high_fee else _("fee")
        # TRANSLATOR_NOTE: Technical term, should probably NOT be translated in most languages
        op_return_label = _("OP_RETURN") + warning_mark if psbt_parser.burn_amount > 0 else _("OP_RETURN")

        labels = {
            # TRANSLATOR_NOTE: Single-input transaction label in the tx-flow diagram
            "one_input": _("1 input"),
            # TRANSLATOR_NOTE: Input number will be inserted (e.g. "input 3")
            "input_n": _("input {}"),
            # TRANSLATOR_NOTE: Indicates that items have been omitted from a series: e.g. "1, 2, 3, [...], 8"
            "ellipsis_series": _("[ ... ]"),
            # TRANSLATOR_NOTE: Inserts the recipient number (e.g. the fifth one is: "recipient 5")
            "recipient_n": _("recipient {}"),
            "recipient_1": _("recipient 1"),
            "recipient_singular": _("recipient"),
            "self_transfer": _("self-transfer"),
            "fee": fee_label,
            "op_return": op_return_label,
            # TRANSLATOR_NOTE: Label for a change output in the PSBT Overview flow diagram
            "change": _("change"),
        }

        # Run the overview screen (its run_screen tears down the loading spinner).
        selected_menu_num = self.run_screen(
            "psbt_overview_screen",
            title=_("Review Transaction"),
            button_data=[ButtonOption("Review details")],
            btc_amount=btc_amount_from_sats(headline_sats),
            num_inputs=psbt_parser.num_inputs,
            num_self_transfer_outputs=num_self_transfer_outputs,
            num_change_outputs=num_change_outputs,
            destination_addresses=psbt_parser.destination_addresses,
            has_op_return=psbt_parser.num_op_returns > 0,
            labels=labels,
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            self.controller.psbt_seed = None
            return Destination(BackStackView)

        if len(psbt_parser.warnings) > 0:
            return Destination(PSBTWarningView)

        else:
            return Destination(PSBTMathView)



class PSBTWarningView(View):
    """
    Shows the psbt's warning at warning_index and then moves on to the next one. Once
    every warning has been shown, redirects to PSBTMathView instead.
    """
    CONTINUE = ButtonOption("Continue")

    def __init__(self, warning_index: int = 0):
        super().__init__()
        self.warning_index = warning_index

        if warning_index >= len(self.controller.psbt_parser.warnings):
            self.set_redirect(Destination(PSBTMathView))
            return


    def run(self):
        psbt_parser: PSBTParser = self.controller.psbt_parser
        warning = psbt_parser.warnings[self.warning_index]
        if warning == PSBTParser.WARNING__OP_RETURN_BURN:
            status_type = StatusType.DIRE_WARNING
            # TRANSLATOR_NOTE: Total sats destroyed by this transaction's OP_RETURN outputs (e.g. "10,000 sats")
            status_headline = _("{} sats").format(f"{psbt_parser.burn_amount:,}")
            # TRANSLATOR_NOTE: "Burns" means the sats are destroyed: sent to OP_RETURN outputs, which can never be spent. "OP_RETURN" is a technical term, should probably NOT be translated in most languages
            text = _("This transaction burns these sats in OP_RETURN outputs. They can never be spent.")

        elif warning == PSBTParser.WARNING__HIGH_FEE:
            status_type = StatusType.DIRE_WARNING
            status_headline = _("High Fee!")
            # TRANSLATOR_NOTE: Variable is the percentage of the total output value (excluding change) that the fee exceeds. (e.g. "This transaction has a fee higher than 25% of the total output value (excluding change).") If your language uses the percent sign ("%"), your translation must also use two percent signs ("%%") due to python formatting oddities. "{}%%" will be rendered as "25%".
            text = _("This transaction has a fee higher than {}%% of the total output value (excluding change).").format(PSBTParser.HIGH_FEES_WARNING_THRESHOLD).replace("%%", "%")

        elif warning == PSBTParser.WARNING__NO_CHANGE:
            status_type = StatusType.WARNING
            # TRANSLATOR_NOTE: User will receive no change back; the inputs to this transaction are fully spent
            status_headline = _("Full Spend!")
            text = _("This transaction spends its entire input value. No change is coming back to your wallet.")

        elif warning == PSBTParser.WARNING__CHANGE_ADDRESS_INDEX_BEYOND_WINDOW:
            status_type = StatusType.WARNING
            # TRANSLATOR_NOTE: Warns that funds are coming back to the user's own wallet (as change or a self-transfer) at an address far beyond the ones this transaction spends from, which their wallet may not look far enough ahead to find.
            status_headline = _("Distant Address")
            text = _("Funds return to an address far beyond the ones being spent. Your wallet may not find them.")

        else:
            raise Exception(f"Unhandled psbt warning: {warning}")

        selected_menu_num = self.run_status_screen(
            status_type=status_type,
            status_headline=status_headline,
            text=text,
            button_data=[self.CONTINUE],
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        # Only one exit point
        return Destination(
            PSBTWarningView,
            view_args=dict(warning_index=self.warning_index + 1),
            skip_current_view=True,  # Prevent going BACK to WarningViews
        )



class PSBTMathView(View):
    """
        Follows the Overview pictogram. Shows:
        + total input value
        - recipients' value
        - fees
        -------------------
        + change value
    """
    def run(self):
        from seedsigner.gui.lvgl_config import format_btc, format_sats
        psbt_parser: PSBTParser = self.controller.psbt_parser
        if not psbt_parser:
            # Should not be able to get here
            return Destination(MainMenuView)

        num_recipients = psbt_parser.num_destinations
        input_amount = psbt_parser.verified_input_amount

        # Denomination + host-formatted (integer-math) amount strings. The native screen
        # right-aligns and pads them into the fee equation, so we pass them UNPADDED. Btc
        # mode keeps the fee in sats (parity with the PIL math screen).
        if input_amount > 1_000_000:
            denomination = "btc"
            unit_word = _("btc")
            amounts = {
                "input": format_btc(input_amount),
                "spend": format_btc(psbt_parser.spend_amount),
                "fee": str(psbt_parser.fee_amount),
                "change": format_btc(psbt_parser.change_amount),
            }
        else:
            denomination = "sats"
            unit_word = _("sats")
            amounts = {
                "input": format_sats(input_amount),
                "spend": format_sats(psbt_parser.spend_amount),
                "fee": format_sats(psbt_parser.fee_amount),
                "change": format_sats(psbt_parser.change_amount),
            }

        fee_label = _("fee") + " (!)" if psbt_parser.is_high_fee else _("fee")

        # Already-localized (and pluralized) info words drawn after each amount.
        labels = {
            "inputs": ngettext("input", "inputs", psbt_parser.num_inputs),
            "recipients": ngettext("recipient", "recipients", num_recipients),
            "fee": fee_label,
            # TRANSLATOR_NOTE: Denomination is inserted (e.g. your "btc change" or "sats change")
            "change": _("{} change").format(unit_word),
        }

        selected_menu_num = self.run_screen(
            "psbt_math_screen",
            title=_("Transaction Math"),
            button_data=[ButtonOption("Review recipients")],
            denomination=denomination,
            num_recipients=num_recipients,
            amounts=amounts,
            labels=labels,
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        if len(psbt_parser.destination_addresses) > 0:
            return Destination(PSBTAddressDetailsView, view_args={"address_num": 0})

        elif psbt_parser.num_change_outputs > 0:
            # This is a self-transfer
            return Destination(PSBTChangeDetailsView, view_args={"change_address_num": 0})

        elif psbt_parser.num_op_returns > 0:
            # No recipient and no change, so every output is an OP_RETURN
            return Destination(PSBTOpReturnView)

        else:
            return Destination(PSBTFinalizeView)



class PSBTAddressDetailsView(View):
    """
        Shows the recipient's address and amount they will receive
    """
    def __init__(self, address_num):
        super().__init__()
        self.address_num = address_num


    def run(self):
        from seedsigner.gui.lvgl_config import btc_amount_from_sats
        psbt_parser: PSBTParser = self.controller.psbt_parser

        if not psbt_parser:
            # Should not be able to get here
            raise Exception("Routing error")

        # TRANSLATOR_NOTE: Future-tense used to indicate that this transaction will send this amount, as opposed to "Send" on its own which could be misread as an instant command (e.g. "Send Now").
        title = _("Will Send")
        if psbt_parser.num_destinations > 1:
            title += f" (#{self.address_num + 1})"

        button_data = []
        if self.address_num < psbt_parser.num_destinations - 1:
            button_data.append(ButtonOption("Next recipient"))
        else:
            # TRANSLATOR_NOTE: Short for "Next step"
            button_data.append(ButtonOption("Next"))

        selected_menu_num = self.run_screen(
            "psbt_address_details_screen",
            title=title,
            button_data=button_data,
            address=psbt_parser.destination_addresses[self.address_num],
            # Network code (SettingsConstants M/T/R) tints the address head/tail on the screen.
            network=self.settings.get_value(SettingsConstants.SETTING__NETWORK),
            btc_amount=btc_amount_from_sats(psbt_parser.destination_amounts[self.address_num]),
        )
        
        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        if self.address_num < len(psbt_parser.destination_addresses) - 1:
            # Show the next receive addr
            return Destination(PSBTAddressDetailsView, view_args={"address_num": self.address_num + 1})

        elif psbt_parser.change_amount > 0:
            # Move on to display change
            return Destination(PSBTChangeDetailsView, view_args={"change_address_num": 0})

        elif psbt_parser.num_op_returns > 0:
            return Destination(PSBTOpReturnView)

        else:
            # There's no change output to verify. Move on to sign the PSBT.
            return Destination(PSBTFinalizeView)



class BasePSBTChangeView(View):
    """
    Base class for the Views that step through the psbt's change outputs, one
    change_address_num at a time.
    """
    def __init__(self, change_address_num: int):
        super().__init__()
        self.change_address_num = change_address_num


    def get_next_destination(self, skip_current_view: bool = False) -> Destination:
        psbt_parser: PSBTParser = self.controller.psbt_parser
        if self.change_address_num < psbt_parser.num_change_outputs - 1:
            return Destination(PSBTChangeDetailsView, view_args={"change_address_num": self.change_address_num + 1}, skip_current_view=skip_current_view)

        elif psbt_parser.num_op_returns > 0:
            return Destination(PSBTOpReturnView, skip_current_view=skip_current_view)

        else:
            # There's no more change to verify. Move on to sign the PSBT.
            return Destination(PSBTFinalizeView, skip_current_view=skip_current_view)



class PSBTChangeDetailsView(BasePSBTChangeView):
    NEXT = ButtonOption("Next")
    SKIP_VERIFICATION = ButtonOption("Skip verification")
    VERIFY_MULTISIG = ButtonOption("Verify multisig change")
    VERIFY_MULTISIG_ADDR = ButtonOption("Verify multisig addr")

    def run(self):
        from seedsigner.gui.lvgl_config import btc_amount_from_sats
        psbt_parser: PSBTParser = self.controller.psbt_parser

        if not psbt_parser:
            # Should not be able to get here
            return Destination(MainMenuView)

        change_data = psbt_parser.get_change_data(change_num=self.change_address_num)
        verified_derivation_path = change_data.get("verified_derivation_path")
        is_change_derivation_path = PSBTParser.is_change_branch(verified_derivation_path)
        derivation_path_addr_index = verified_derivation_path[-1]

        if is_change_derivation_path:
            # TRANSLATOR_NOTE: The amount you're receiving back from the transaction
            title = _("Your Change")
        else:
            title = _("Self-Transfer")

        is_change_addr_verified = False
        is_unverified_warning = False
        if psbt_parser.is_multisig:
            if psbt_parser.verified_multisig_descriptor is not None:
                is_change_addr_verified = True
                button_data = [self.NEXT]
            else:
                if is_change_derivation_path:
                    verify_multisig = self.VERIFY_MULTISIG
                else:
                    verify_multisig = self.VERIFY_MULTISIG_ADDR
                button_data = [verify_multisig, self.SKIP_VERIFICATION]

                if not psbt_parser.are_cosigners_resolved:
                    is_unverified_warning = True
                    if is_change_derivation_path:
                        # TRANSLATOR_NOTE: The amount you're receiving back from the transaction, not yet verified as going to your wallet
                        title = _("Unverified Change")
                    else:
                        title = _("Unverified Self-Transfer")
        else:
            # The PSBTParser already proves that single sig change outputs are owned by
            # this seed.
            is_change_addr_verified = True
            button_data = [self.NEXT]

        if is_change_derivation_path:
            # TRANSLATOR_NOTE: Describes the address type (change or receive)
            addr_type = _("change address")
        else:
            addr_type = _("receive address")
        # TRANSLATOR_NOTE: Symbol for index number, e.g. "address #3"
        index_num_symbol = _("#")
        # note: NOT marking this for translation, hoping that the var ordering will not
        # need to change in other languages.
        address_type_label = f"{addr_type} {index_num_symbol}{derivation_path_addr_index}"
        if is_unverified_warning:
            address_type_label += " (?)"
        if change_data.get("address_index_beyond_window"):
            address_type_label += " (!)"

        selected_menu_num = self.run_screen(
            "psbt_change_details_screen",
            title=title,
            button_data=button_data,
            address=change_data.get("address"),
            # Network code (SettingsConstants M/T/R) tints the address head/tail on the screen.
            network=self.settings.get_value(SettingsConstants.SETTING__NETWORK),
            btc_amount=btc_amount_from_sats(change_data.get("amount")),
            address_type_label=address_type_label,
            is_verified=is_change_addr_verified,
            verified_text=_("Address verified!"),
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        elif button_data[selected_menu_num] == self.SKIP_VERIFICATION and not psbt_parser.are_cosigners_resolved:
            return Destination(PSBTUnverifiedChangeWarningView, view_args={"change_address_num": self.change_address_num})

        elif button_data[selected_menu_num] == self.NEXT or button_data[selected_menu_num] == self.SKIP_VERIFICATION:
            return self.get_next_destination()

        elif button_data[selected_menu_num] == self.VERIFY_MULTISIG or button_data[selected_menu_num] == self.VERIFY_MULTISIG_ADDR:
            from seedsigner.controller import Controller
            from seedsigner.views.seed_views import LoadMultisigWalletDescriptorView
            self.controller.resume_main_flow = Controller.FLOW__PSBT
            return Destination(LoadMultisigWalletDescriptorView)



class PSBTUnverifiedChangeWarningView(BasePSBTChangeView):
    """
    Reached when the user skips verifying a multisig change output in a psbt whose
    inputs' cosigners are unresolved.
    """
    PROCEED_ANYWAY = ButtonOption("Proceed anyway")

    def run(self):
        psbt_parser: PSBTParser = self.controller.psbt_parser
        change_data = psbt_parser.get_change_data(change_num=self.change_address_num)
        if PSBTParser.is_change_branch(change_data["verified_derivation_path"]):
            status_headline = _("Unverified Change")
        else:
            status_headline = _("Unverified Self-Transfer")

        button_data = [self.PROCEED_ANYWAY]
        selected_menu_num = self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Caution"),
            status_headline=status_headline,
            text=_("This address can't be verified as yours unless you scan your descriptor."),
            button_data=button_data,
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        elif button_data[selected_menu_num] == self.PROCEED_ANYWAY:
            return self.get_next_destination(skip_current_view=True)



class PSBTSeedCannotSignView(View):
    SELECT_DIFFERENT_SEED = ButtonOption("Select a different seed")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.CUSTOM,
            icon=SeedSignerIconConstants.INFO,
            icon_color=GUIConstants.INFO_COLOR,
            title=_("Seed Can't Sign"),
            text=_("None of the inputs in this transaction are controlled by this seed."),
            button_data=[self.SELECT_DIFFERENT_SEED],
            show_back_button=False,
        )

        return Destination(PSBTSelectSeedView, clear_history=True)



class PSBTOutputOwnershipClaimFailedView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Likely an Attack!"),
            text=_("The transaction's change/self-transfer output is not going back to your wallet."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTInputOwnershipClaimFailedView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            text=_("This transaction incorrectly claims that one of its inputs belongs to this seed."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTSurplusDerivationPathsView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction claims too many keys for one of its outputs."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTMixedDerivationPathTypesView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction claims taproot and non-taproot keys for the same script."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTMalformedOpReturnView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction's OP_RETURN data is malformed."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTUnsupportedDerivationPathView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction uses a key of yours that this device will not sign with."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTOutputOwnershipContradictionView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Likely an Attack!"),
            # TRANSLATOR_NOTE: The transaction/psbt contains a deception that we consider an attack.
            text=_("This transaction misrepresents where one of its outputs pays."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTInputOwnershipContradictionView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Likely an Attack!"),
            # TRANSLATOR_NOTE: The transaction/psbt contains a deception that we consider an attack.
            text=_("This transaction misrepresents which keys own an input."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTNegativeFeeView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction's outputs spend more than its inputs hold, which is impossible.
            text=_("This transaction's outputs send more than its inputs provide."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTMissingInputScriptView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction left out a script that one of its inputs needs."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTInputScriptMismatchView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Likely an Attack!"),
            # TRANSLATOR_NOTE: The transaction/psbt contains a deception that we consider an attack.
            text=_("This transaction supplied the wrong script for one of its inputs."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTExtraneousInputScriptView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction supplied an extra script for one of its inputs."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTUnsupportedScriptPathView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Not Yet Implemented"),
            status_headline=None,
            text=_("This transaction needs a taproot script path signature."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTUnexpectedChangeDerivationPathView(View):
    DISCARD = ButtonOption("Discard transaction")

    def __init__(self, derivation_path: list[int]):
        super().__init__()
        self.derivation_path = derivation_path


    def run(self):
        from embit import bip32

        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Unsafe Derivation Path"),
            # TRANSLATOR_NOTE: Variable is a derivation path such as "m/84'/0'/0'/5/0", shown on its own line, where this transaction sends funds back to the user's seed. "Our" refers to SeedSigner.
            text=_("{}\nfailed our safety checks.").format(bip32.path_to_str(self.derivation_path).replace("h", "'")),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTUnverifiableMixedInputBasePathsView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: This transaction includes inputs from multiple wallets (accounts) controlled by this seed. This can be allowed for some script types, but not this one.
            text=_("Inputs from multiple wallets: cannot complete verification for this script type."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTUnsortedMultisigKeysView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            text=_("This transaction has an output whose keys are not properly sorted. BIP-67 compliance is required."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTInputDescriptorMismatchView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        button_data = [self.DISCARD]
        selected_menu_num = self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Wrong Descriptor"),
            status_headline=_("Descriptor Mismatch"),
            text=_("This descriptor is not for the wallet this transaction spends from."),
            button_data=button_data,
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        elif button_data[selected_menu_num] == self.DISCARD:
            return Destination(MainMenuView, clear_history=True)



class PSBTAddressVerificationFailedView(View):
    def __init__(self, is_change: bool = True):
        super().__init__()
        self.is_change = is_change


    def run(self):
        # TRANSLATOR_NOTE: Variable is either "change" or "self-transfer".
        text = _("The descriptor matches the transaction's inputs, but not its {} address.").format(_("change") if self.is_change else _("self-transfer"))

        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Address Verification Failed"),
            text=text,
            button_data=[ButtonOption("Discard transaction")],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTInputAmountVerificationFailedView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.DIRE_WARNING,
            title=_("Suspicious Transaction"),
            status_headline=_("Likely an Attack!"),
            text=_("This transaction's input amounts cannot be verified, so its fee cannot be trusted."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTMissingInputUtxoView(View):
    DISCARD = ButtonOption("Discard transaction")

    def run(self):
        self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Problem"),
            status_headline=None,
            # TRANSLATOR_NOTE: The transaction/psbt has an error but does not seem to be malicious.
            text=_("This transaction is missing required data for one of its inputs."),
            button_data=[self.DISCARD],
            show_back_button=False,
        )

        return Destination(MainMenuView, clear_history=True)



class PSBTOpReturnView(View):
    """
        Shows one OP_RETURN output's data. `op_return_num` picks the output.
    """
    def __init__(self, op_return_num: int = 0):
        super().__init__()
        self.op_return_num = op_return_num


    def run(self):
        psbt_parser: PSBTParser = self.controller.psbt_parser

        if not psbt_parser:
            # Should not be able to get here
            raise Exception("Routing error")

        op_return_bytes = psbt_parser.op_return_data[self.op_return_num]
        burn_amount = psbt_parser.op_return_amounts[self.op_return_num]

        if psbt_parser.num_op_returns > 1:
            # TRANSLATOR_NOTE: Title for one of several OP_RETURN outputs (e.g. "OP_RETURN (#2)"). "OP_RETURN" is a technical term, should probably NOT be translated in most languages
            title = _("OP_RETURN (#{})").format(self.op_return_num + 1)
        else:
            # TRANSLATOR_NOTE: Technical term, should probably NOT be translated in most languages
            title = _("OP_RETURN")

        if burn_amount > 0:
            title = f"{title} ({burn_amount:,} sats)"

        # The host owns the bytes and the human-readable heuristic; the native screen takes
        # the already-decoded form (text OR hex), never raw bytes.
        op_return_kwargs = {}
        try:
            op_return_kwargs["text"] = op_return_bytes.decode(errors="strict")
        except UnicodeError:
            # MicroPython raises UnicodeError (no UnicodeDecodeError subclass).
            op_return_kwargs["hex"] = op_return_bytes.hex()
            # TRANSLATOR_NOTE: Shown when displaying OP_RETURN as non-human-readable hexadecimal data
            op_return_kwargs["hex_label"] = _("raw hex data")

        selected_menu_num = self.run_screen(
            "psbt_op_return_screen",
            title=title,
            button_data=[ButtonOption("Next")],
            **op_return_kwargs,
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        if self.op_return_num < psbt_parser.num_op_returns - 1:
            return Destination(PSBTOpReturnView, view_args={"op_return_num": self.op_return_num + 1})

        return Destination(PSBTFinalizeView)



class PSBTFinalizeView(View):
    """
    """
    APPROVE_PSBT = ButtonOption("Approve transaction")

    
    def run(self):
        from embit.psbt import PSBT

        psbt_parser: PSBTParser = self.controller.psbt_parser
        psbt: PSBT = self.controller.psbt

        if not psbt_parser:
            # Should not be able to get here
            return Destination(MainMenuView)

        # Custom large-icon status screen: the SIGN glyph in the info color over a
        # click-to-approve prompt (native parity with the PIL PSBTFinalizeScreen).
        selected_menu_num = self.run_status_screen(
            status_type=StatusType.CUSTOM,
            icon=SeedSignerIconConstants.SIGN,
            icon_color=GUIConstants.INFO_COLOR,
            title=_("Sign Transaction"),
            text=_("Click to approve this transaction"),
            button_data=[self.APPROVE_PSBT],
        )

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)

        else:
            # Signing can take a while on larger PSBTs; show a spinner while it runs.
            # Fire-and-forget spinner; the next screen's run_screen tears it down.
            from seedsigner.gui.lvgl_screen_runner import run_loading_screen
            run_loading_screen(_("Signing..."))

            # Sign PSBT
            sig_cnt = PSBTParser.sig_count(psbt)
            psbt.sign_with(psbt_parser.root)
            trimmed_psbt = PSBTParser.trim(psbt)

            if sig_cnt == PSBTParser.sig_count(trimmed_psbt):
                # Signing failed / didn't do anything
                return Destination(PSBTSigningErrorView)
            
            else:
                self.controller.psbt = trimmed_psbt
                return Destination(PSBTSignedQRDisplayView)



class PSBTSignedQRDisplayView(View):
    def run(self):
        from seedsigner.models.encode_qr import UrPsbtQrEncoder

        qr_encoder = UrPsbtQrEncoder(
            psbt=self.controller.psbt,
            qr_density=self.settings.get_value(SettingsConstants.SETTING__QR_DENSITY),
        )
        self.run_qr_display_screen(qr_encoder=qr_encoder)

        # We're done with this PSBT. Route back to MainMenuView which always
        # clears all ephemeral data (except in-memory seeds).
        return Destination(MainMenuView, clear_history=True)



class PSBTSigningErrorView(View):
    SELECT_DIFF_SEED = ButtonOption("Select different seed")
    
    def run(self):
        psbt_parser: PSBTParser = self.controller.psbt_parser
        if not psbt_parser:
            # Should not be able to get here
            return Destination(MainMenuView)

        # Just a warning here; only use dire_warning for true security risks.
        selected_menu_num = self.run_status_screen(
            status_type=StatusType.WARNING,
            title=_("Transaction Error"),
            status_headline=_("Signing Failed"),
            text=_("Signing with this seed did not add a valid signature."),
            button_data=[self.SELECT_DIFF_SEED],
        )

        if selected_menu_num == 0:
            # clear seed selected for psbt signing since it did not add a valid signature
            self.controller.psbt_seed = None
            return Destination(PSBTSelectSeedView, clear_history=True)

        if selected_menu_num == RET_CODE__BACK_BUTTON:
            return Destination(BackStackView)
