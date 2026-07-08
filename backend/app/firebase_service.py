import os
import firebase_admin
from firebase_admin import credentials, firestore, messaging

# Initialize Firebase Admin SDK
# Busca la clave en la raíz del proyecto o en la variable de entorno FIREBASE_CRED_PATH
cred_path = os.getenv('FIREBASE_CRED_PATH', os.path.join(os.path.dirname(__file__), '..', '..', 'serviceAccountKey.json'))
if os.path.exists(cred_path):
    cred = credentials.Certificate(cred_path)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
else:
    # Si no existe la clave, no se inicializa y se sigue sin error crítico
    db = None
    print('⚠️ Firebase credentials not found – Firebase features disabled')

def save_signal_to_firestore(signal_data: dict):
    """Guarda la señal en la colección `signals` de Firestore.
    El documento se identifica por `asset_id` + timestamp.
    """
    if db is None:
        return False
    try:
        doc_ref = db.collection('signals').document(f"{signal_data.get('asset_id')}_{signal_data.get('timestamp')}")
        doc_ref.set(signal_data)
        return True
    except Exception as e:
        print(f'❌ Error guardando en Firestore: {e}')
        return False

def send_fcm_notification(title: str, body: str, token: str = None):
    """Envía una notificación push vía FCM.
    Si `token` es None, se envía a un topic llamado `signals` (debes suscribirte desde el cliente).
    """
    if not firebase_admin._apps:
        return False
    try:
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            token=token,
            topic='signals' if token is None else None,
        )
        response = messaging.send(message)
        print(f'✅ Notificación enviada: {response}')
        return True
    except Exception as e:
        print(f'❌ Error enviando notificación FCM: {e}')
        return False
