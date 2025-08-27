from web3 import Web3
import json
import os


def load_contract_data():
    """Load ABI and bytecode from the compiled contract JSON file."""
    contract_path = os.path.join(os.path.dirname(__file__), '..', 'ethereum', 'build', 'contracts',
                                 'DigitalPassport.json')
    with open(contract_path, 'r') as f:
        contract_data = json.load(f)
    return contract_data['abi'], contract_data['bytecode']


class DigitalPassportException(Exception):
    pass


class DigitalPassport:
    def __init__(self, wallet_address=None, private_key=None, contract_address=None,
                 ganache_url='http://127.0.0.1:7545'):
        """
        Initialize the DigitalPassport contract interface.
        
        Args:
            wallet_address: The wallet address to use for transactions
            private_key: The private key for the wallet
            contract_address: The deployed contract address
            ganache_url: The Ganache RPC URL (default: http://127.0.0.1:7545)
        """
        if not wallet_address:
            raise ValueError("wallet_address is required")
        if not private_key:
            raise ValueError("private_key is required")
        if not contract_address:
            raise ValueError("contract_address is required")

        self.wallet_address = wallet_address
        self.private_key = private_key
        self.contract_address = contract_address

        # Load ABI and bytecode from compiled contract file
        self.abi, self.bytecode = load_contract_data()

        # Connect to Ganache
        self.web3 = Web3(Web3.HTTPProvider(ganache_url))

        # Check if connected
        if not self.web3.is_connected():
            print('Failed to connect to Ganache')
            exit()

        self.contract = self.web3.eth.contract(address=self.contract_address, abi=self.abi)

    def _send_transaction(self, function_call, operation_name):
        """Helper method to send transaction and check for success."""
        nonce = self.web3.eth.get_transaction_count(self.web3.to_checksum_address(self.wallet_address))
        txn = function_call.build_transaction(
            {'chainId': 1337,  # Ganache default chain ID
             'gas': 2000000,
             'gasPrice': self.web3.to_wei('1', 'gwei'),
             'nonce': nonce,
             })
        signed_txn = self.web3.eth.account.sign_transaction(txn, private_key=self.private_key)

        # Send the transaction and wait for receipt
        txn_hash = self.web3.eth.send_raw_transaction(signed_txn.raw_transaction)
        receipt = self.web3.eth.wait_for_transaction_receipt(txn_hash)

        # Check if transaction was successful
        if receipt.status == 0:
            # Try to get the revert reason
            revert_reason = self._get_revert_reason(txn_hash)
            error_msg = f"Transaction failed: {operation_name}"
            if revert_reason:
                error_msg += f" - Reason: {revert_reason}"
            raise DigitalPassportException(error_msg)

        print(f'Transaction successful: {operation_name} - {txn_hash.hex()}')
        return receipt

    def _get_revert_reason(self, txn_hash):
        """Extract revert reason from failed transaction."""
        try:
            # Get the transaction receipt
            receipt = self.web3.eth.get_transaction_receipt(txn_hash)
            # Get the original transaction
            tx = self.web3.eth.get_transaction(txn_hash)

            # Replay the transaction to get the revert reason
            try:
                self.web3.eth.call({
                    'to': tx['to'],
                    'from': tx['from'],
                    'value': tx['value'],
                    'data': tx['input'],
                    'gas': tx['gas'],
                    'gasPrice': tx['gasPrice']
                }, tx['blockNumber'] - 1)
            except Exception as e:
                # The exception message should contain the revert reason
                error_msg = str(e)
                if 'revert' in error_msg.lower():
                    # Extract the reason from the error message
                    if 'execution reverted:' in error_msg:
                        return error_msg.split('execution reverted: ')[1].strip()
                    elif 'revert' in error_msg:
                        return error_msg
                return error_msg
        except Exception:
            return None
        return None

    def get_passports(self, _device_id: str):
        """Parameters:
        _device_id (str): bytes32 type in Solidity"""
        return self.contract.functions.getPassports(_device_id).call()

    def get_all_users(self):
        return self.contract.functions.getAllUsers().call()

    def get_all_auditors(self):
        return self.contract.functions.getAllAuditors().call()

    def add_auditor(self, _auditor: str, _name: str):
        """Parameters:
        _auditor (str): address type in Solidity
        _name (str): string type in Solidity"""
        return self._send_transaction(
            self.contract.functions.addAuditor(_auditor, _name),
            f"addAuditor({_auditor}, {_name})"
        )

    def add_user(self, _user: str, _name: str):
        """Parameters:
        _user (str): address type in Solidity
        _name (str): string type in Solidity"""
        return self._send_transaction(
            self.contract.functions.addUser(_user, _name),
            f"addUser({_user}, {_name})"
        )

    def add_digital_passport_version(self, _device_id: str, _hash: str):
        """Parameters:
        _device_id (str): bytes32 type in Solidity
        _hash (str): bytes32 type in Solidity"""
        return self._send_transaction(
            self.contract.functions.addDigitalPassportVersion(_device_id, _hash),
            f"addDigitalPassportVersion({_device_id}, {_hash})"
        )

    def do_audit(self, _device_id: str, _index: int):
        """Parameters:
        _device_id (str): bytes32 type in Solidity
        _index (int): uint256 type in Solidity"""
        return self._send_transaction(
            self.contract.functions.doAudit(_device_id, _index),
            f"doAudit({_device_id}, {_index})"
        )

    def change_device_owner(self, _device_id: str, _new_owner: str):
        """Parameters:
        _device_id (str): bytes32 type in Solidity
        _new_owner (str): address type in Solidity"""
        return self._send_transaction(
            self.contract.functions.changeDeviceOwner(_device_id, _new_owner),
            f"changeDeviceOwner({_device_id}, {_new_owner})"
        )

    def get_owner(self):
        """Get the contract owner address"""
        return self.contract.functions.getOwner().call()

    def propose_co2_offer(self, _offer_hash: str, _recipient: str):
        """Parameters:
        _offer_hash (str): bytes32 type in Solidity
        _recipient (str): address type in Solidity"""
        return self._send_transaction(
            self.contract.functions.proposeCO2Offer(_offer_hash, _recipient),
            f"proposeCO2Offer({_offer_hash}, {_recipient})"
        )

    def accept_co2_offer(self, _offer_hash: str):
        """Parameters:
        _offer_hash (str): bytes32 type in Solidity"""
        return self._send_transaction(
            self.contract.functions.acceptCO2Offer(_offer_hash),
            f"acceptCO2Offer({_offer_hash})"
        )

    def get_co2_offer_status(self, _offer_hash: str):
        """Parameters:
        _offer_hash (str): bytes32 type in Solidity
        Returns: tuple of (proposer, recipient, proposer_accepted, recipient_accepted, proposal_timestamp, acceptance_timestamp, expired)"""
        return self.contract.functions.getCO2OfferStatus(_offer_hash).call()

    def is_offer_expired(self, _offer_hash: str):
        """Parameters:
        _offer_hash (str): bytes32 type in Solidity
        Returns: bool - True if offer is expired"""
        return self.contract.functions.isOfferExpired(_offer_hash).call()
