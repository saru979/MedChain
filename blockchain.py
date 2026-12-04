import hashlib
import json
import time
import requests

from datetime import date
from copy import deepcopy

from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256
# Mining difficulty
MINING_DIFFICULTY = "00"
# First block of the blockchain
GENESIS = {
    "block_number": 1,
    "timestamp": 0,
    "transactions": [],
    "nonce": 0,
    "previous_hash": "00"
}
def canonical(value):
    # Convert Python data into a consistent JSON byte format
    json_data = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":")
    )

    return json_data.encode()

def sign(key, transaction):
    # Sign a transaction using the sender's RSA private key
    transaction_data = canonical(transaction)

    transaction_hash = SHA256.new(transaction_data)

    signature = pkcs1_15.new(key).sign(transaction_hash)

    return signature.hex()

class Blockchain:

    def __init__(self, participants):
        self.participants = participants

        # Confirmed blockchain records
        self.chain = [deepcopy(GENESIS)]

        # Transactions waiting to be mined
        self.transactions = []

        # Registered peer nodes
        self.nodes = set()

    @staticmethod
    def hash(block):
    # Generate the SHA-256 hash of a block

        block_data = canonical(block)

        block_hash = hashlib.sha256(block_data)

        return block_hash.hexdigest()

    @staticmethod
    def valid_proof(transactions, last_hash, nonce):
        #Check whether the nonce satisfies the required mining difficulty
        proof_data = [
            transactions,
            last_hash,
            nonce
        ]
        encoded_data = canonical(proof_data)

        proof_hash = hashlib.sha256(
            encoded_data
        ).hexdigest()

        return proof_hash.startswith(MINING_DIFFICULTY)

    def proof_of_work(self):
    # Search for a valid nonce by repeatedly increasing its value until the proof hash starts with 00
        previous_block = self.chain[-1]

        previous_hash = self.hash(previous_block)

        nonce = 0

        while not self.valid_proof(
            self.transactions,
            previous_hash,
            nonce
        ):
            nonce += 1

        return nonce
# Block Creation
    def create_block(self, nonce, previous_hash):
        block = {
            "block_number": len(self.chain) + 1,
            "timestamp": time.time(),
            "transactions": self.transactions,
            "nonce": nonce,
            "previous_hash": previous_hash
        }

        self.chain.append(block)
        # Clear pending transactions after mining
        self.transactions = []

        return block
    
    def verify_transaction_signature(self, transaction):
    
        try:
            sender = transaction["sender"]

            sender_details = self.participants[sender]

            public_key_data = sender_details["public_key"]

            public_key = RSA.import_key(public_key_data)

            # Remove signature before calculating the hash
            transaction_payload = {
                key: value
                for key, value in transaction.items()
                if key != "signature"
            }

            encoded_payload = canonical(
                transaction_payload
            )

            transaction_hash = SHA256.new(
                encoded_payload
            )

            signature = bytes.fromhex(
                transaction["signature"]
            )

            verifier = pkcs1_15.new(public_key)

            verifier.verify(
                transaction_hash,
                signature
            )

            return True

        except (ValueError, TypeError, KeyError):

            return False

    def register_medicine(self, state, transaction):
       # Register a new medicine batch .Only manufacturers can register medicine batches
        # Each batch must have a unique batch ID

        sender = transaction["sender"]
        recipient = transaction["recipient"]
        batch_id = transaction["batch_id"]

        sender_role = self.participants[sender]["role"]
        if sender_role != "manufacturer":
            raise ValueError(
                "Unauthorized or duplicate registration"
            )
        if recipient != sender:
            raise ValueError(
                "Unauthorized or duplicate registration"
            )
        if batch_id in state:
            raise ValueError(
                "Unauthorized or duplicate registration"
            )

        medicine_name = transaction["medicine"]

        manufactured_date = transaction["manufactured"]

        expiry_date = transaction["expiry"]

        quantity = transaction["quantity"]

        if not medicine_name.strip():
            raise ValueError(
                "Invalid medicine or dates"
            )
        manufactured = date.fromisoformat(
            manufactured_date
        )

        expiry = date.fromisoformat(expiry_date)
        # Expiry must be after manufacturing date
        if expiry <= manufactured:
            raise ValueError(
                "Invalid medicine or dates"
            )
 # Validate medicine quantity
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid quantity")
 # Store the initial medicine batch information
        state[batch_id] = {
            "medicine": medicine_name,
            "manufacturer": sender,
            "expiry": expiry_date,
            "manufactured": manufactured_date,
            "quantity": quantity,
            "owner": sender,
            "recalled": False
        }
    def transfer_medicine(self, state, transaction):
    #Transfer ownership of a medicine batch
        sender = transaction["sender"]
        recipient = transaction["recipient"]
        batch_id = transaction["batch_id"]

        # Check whether the batch exists
        if batch_id not in state:
            raise ValueError("Medicine batch not found")

        medicine_batch = state[batch_id]

        current_owner = medicine_batch["owner"]
        if current_owner != sender:
            raise ValueError(
                "Unauthorized transfer or recalled batch"
            )
        # Recalled medicines cannot be transferred
        if medicine_batch["recalled"]:
            raise ValueError(
                "Unauthorized transfer or recalled batch"
            )

        if recipient not in self.participants:
            raise ValueError("Invalid supply chain route")

        sender_role = self.participants[sender]["role"]

        recipient_role = self.participants[recipient]["role"]

        allowed_routes = {
            "manufacturer": "distributor",
            "distributor": "pharmacy"
        }

        expected_recipient_role = allowed_routes.get(
            sender_role
        )

        if expected_recipient_role != recipient_role:
            raise ValueError("Invalid supply chain route")
        
        transfer_quantity = transaction["quantity"]

        original_quantity = medicine_batch["quantity"]

        if transfer_quantity != original_quantity:
            raise ValueError(
                "Prototype transfers entire batches only"
            )
# Update medicine ownership
        medicine_batch["owner"] = recipient
 # MEDICINE RECALL

    def recall_medicine(self, state, transaction):

        sender = transaction["sender"]
        recipient = transaction["recipient"]
        batch_id = transaction["batch_id"]

        if batch_id not in state:
            raise ValueError("Medicine batch not found")

        medicine_batch = state[batch_id]

        original_manufacturer = medicine_batch[
            "manufacturer"
        ]

        if original_manufacturer != sender:
            raise ValueError(
                "Only original manufacturer can recall"
            )

        if recipient != sender:
            raise ValueError(
                "Only original manufacturer can recall"
            )
        medicine_batch["recalled"] = True

    def apply(self, state, transaction):
#Validate a transaction and apply its changes to the medicine supply chain state.
       
        signature_valid = self.verify_transaction_signature(
            transaction
        )

        if not signature_valid:
            raise ValueError(
                "Invalid signature or unknown sender"
            )

        batch_id = transaction["batch_id"]

        transaction_type = transaction["type"]

        if not isinstance(batch_id, str):
            raise ValueError("Batch ID required")

        if not batch_id.strip():
            raise ValueError("Batch ID required")

        if transaction_type == "REGISTER":

            self.register_medicine(
                state,
                transaction
            )

        elif transaction_type == "TRANSFER":

            self.transfer_medicine(
                state,
                transaction
            )

        elif transaction_type == "RECALL":

            self.recall_medicine(
                state,
                transaction
            )

        else:

            raise ValueError("Unknown transaction type")

    def state(self, chain=None, pending=False):
# Reconstruct the current medicine supply chain state by processing blockchain transactions
# Pending transactions can optionally be included when validating a new transaction
        medicine_state = {}

        if chain is None:
            selected_chain = self.chain
        else:
            selected_chain = chain

        # Process confirmed blockchain transactions
        for block in selected_chain:

            for transaction in block["transactions"]:

                self.apply(
                    medicine_state,
                    transaction
                )
        # Include transactions waiting to be mined
        if pending:

            for transaction in self.transactions:

                self.apply(
                    medicine_state,
                    transaction
                )

        return medicine_state
    
    def submit_transaction(self, transaction):
        current_state = self.state(pending=True)

        self.apply(
            current_state,
            transaction
        )
 # Add only successfully validated transactions
        self.transactions.append(
            deepcopy(transaction)
        )
# BLOCKCHAIN INTEGRITY VALIDATION
   

    def valid_chain(self, chain):
# Validate blockchain integrity by checking:
# 1. Genesis block
#2. Block numbering
#3. Previous block hashes
#4. Proof of Work
#5. Digital signatures
#6. Medicine supply chain rules 

        try:
            if not chain:
                return False
            
            if chain[0] != GENESIS:
                return False
            for block_index in range(1, len(chain)):

                current_block = chain[block_index]

                previous_block = chain[block_index - 1]

                expected_block_number = block_index + 1
                if (
                    current_block["block_number"]
                    != expected_block_number
                ):
                    return False
                previous_hash = self.hash(previous_block)
                if (
                    current_block["previous_hash"]
                    != previous_hash
                ):
                    return False
                if not current_block["transactions"]:
                    return False
                
                proof_valid = self.valid_proof(
                    current_block["transactions"],
                    current_block["previous_hash"],
                    current_block["nonce"]
                )

                if not proof_valid:
                    return False
            self.state(chain)

            return True

        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError
        ):

            return False
 # BLOCK MINING
    def mine(self):
        if not self.transactions:
            raise ValueError("No pending transactions")

        previous_block = self.chain[-1]

        previous_hash = self.hash(previous_block)

        nonce = self.proof_of_work()

        new_block = self.create_block(
            nonce,
            previous_hash
        )

        return new_block
# NETWORK CONSENSUS
    def resolve_conflicts(self):
    #Communicate with registered peer nodes.Replace the local blockchain if another node contains a longer and valid blockchain
        best_chain = self.chain
   
        for node in self.nodes:

            try:

                node_url = node + "/chain"

                response = requests.get(
                    node_url,
                    timeout=3
                )
                response.raise_for_status()

                response_data = response.json()

                candidate_chain = response_data["chain"]

                if len(candidate_chain) <= len(best_chain):
                    continue
                if self.valid_chain(candidate_chain):

                    best_chain = candidate_chain

            except (
                requests.RequestException,
                ValueError,
                KeyError,
                TypeError
            ):
                
                continue
        if best_chain is not self.chain:

            self.chain = best_chain

            previous_transactions = self.transactions

            self.transactions = []
# Revalidate pending transactions against the newly accepted blockchain

            for transaction in previous_transactions:

                try:

                    self.submit_transaction(transaction)

                except (ValueError, KeyError):

                    continue

            return True

        return False
