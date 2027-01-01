
import os
import pyotp

from dotenv import load_dotenv
from neo_api_client import NeoAPI


class KotakClient:

    def __init__(self):
        load_dotenv()

        self.client = NeoAPI(
            consumer_key=os.getenv("KOTAK_CONSUMER_KEY"),
            environment="prod"
        )

        self.authenticated = False

    def authenticate(self):

        totp_secret = os.getenv("KOTAK_TOTP_SECRET")

        if not totp_secret:
            raise ValueError("KOTAK_TOTP_SECRET missing from .env")

        totp = pyotp.TOTP(
            totp_secret.strip().replace(" ", "")
        ).now()

        # Step 1: TOTP login
        self.client.totp_login(
            mobile_number=os.getenv("KOTAK_MOBILE_NUMBER"),
            ucc=os.getenv("KOTAK_UCC"),
            totp=totp
        )

        # Step 2: MPIN validation
        self.client.totp_validate(
            mpin=os.getenv("KOTAK_MPIN")
        )

        self.authenticated = True

        print("Kotak authentication successful.")

        return self.client

    def get_client(self):

        if not self.authenticated:
            raise RuntimeError(
                "Authenticate Kotak client before using it."
            )

        return self.client
