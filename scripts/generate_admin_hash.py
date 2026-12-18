import getpass
from werkzeug.security import generate_password_hash

password = getpass.getpass("Enter the admin password you want to use: ")
confirm  = getpass.getpass("Confirm password: ")

if password != confirm:
    print("Passwords did not match. Run the script again.")
else:
    hashed = generate_password_hash(password)
    print("\nYour password hash (copy this into Railway → Variables → ADMIN_PASSWORD_HASH):\n")
    print(hashed)
    print("\nDo not commit your plain password anywhere. Only the hash above goes into Railway.")