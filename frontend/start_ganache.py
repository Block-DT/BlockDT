import json
import os
import time

from web3 import Web3

from frontend.DigitalPassport import DigitalPassport, load_contract_data
from frontend.test_digital_passport_operations import TestDigitalPassportOperations

config_path = os.path.join(os.path.dirname(__file__), 'config-owner.json')
with open(config_path, 'r') as f:
    config = json.load(f)

p = TestDigitalPassportOperations._start_ganache(config["ganache_port"])
time.sleep(1)

w3 = Web3(Web3.HTTPProvider(config["ganache_url"]))

abi, bytecode = load_contract_data()
contract = w3.eth.contract(abi=abi, bytecode=bytecode)

tx = contract.constructor().build_transaction({
    'from': config["wallet_address"],
    'gas': 6000000,
    'gasPrice': w3.to_wei('20', 'gwei'),
    'nonce': w3.eth.get_transaction_count(config["wallet_address"]),
})

signed_tx = w3.eth.account.sign_transaction(tx, config["private_key"])
tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

print("Deployed contract " + receipt.contractAddress)
config["contract_address"] = receipt.contractAddress

with open(config_path, 'w') as f:
    f.write(json.dumps(config))

config_path_user = os.path.join(os.path.dirname(__file__), 'config-user.json')
with open(config_path_user, 'r') as f:
    config_user = json.load(f)
config_user["contract_address"] = receipt.contractAddress
with open(config_path_user, 'w') as f:
    f.write(json.dumps(config_user))

input("Press Enter to stop ganache")
p.terminate()
print(p.stdout.read())
print(p.stderr.read())
