import { initializeApp } from "firebase/app";
import { getAuth } from "firebase/auth";
import { getFirestore } from "firebase/firestore";

const firebaseConfig = {
    apiKey: "AIzaSyDAVIYjnWSTQ465sIkO73yq5gW5lpoDSgA",
    authDomain: "smc-quant-model-traiding.firebaseapp.com",
    projectId: "smc-quant-model-traiding",
    storageBucket: "smc-quant-model-traiding.firebasestorage.app",
    messagingSenderId: "545552141262",
    appId: "1:545552141262:web:c32d7d6054355ad74af99f"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);

// Exportar servicios para usar en la app
export const auth = getAuth(app);
export const db = getFirestore(app);
export default app;
