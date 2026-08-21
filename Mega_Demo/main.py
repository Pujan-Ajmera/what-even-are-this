from mega import Mega
import os
import dotenv

dotenv.load_dotenv()

username = os.getenv("EMAIL")
password = os.getenv("PASSWORD")

print("EMAIL:", username)
print("PASSWORD SET:", password is not None)

m = Mega()
m.login(username, password)

print(m.get_user())