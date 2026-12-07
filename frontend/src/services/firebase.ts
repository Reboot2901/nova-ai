import { initializeApp, getApps, type FirebaseApp } from 'firebase/app';
import {
  GoogleAuthProvider,
  connectAuthEmulator,
  createUserWithEmailAndPassword,
  getAuth,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  type Auth,
  type User,
} from 'firebase/auth';

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY as string | undefined,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN as string | undefined,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID as string | undefined,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET as string | undefined,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID as string | undefined,
  appId: import.meta.env.VITE_FIREBASE_APP_ID as string | undefined,
};

export function isFirebaseClientConfigured(): boolean {
  return Boolean(firebaseConfig.apiKey && firebaseConfig.projectId);
}

let cachedAuth: Auth | null = null;
let emulatorConnected = false;

function getFirebaseAuthInstance(): Auth | null {
  if (!isFirebaseClientConfigured()) return null;
  if (cachedAuth) return cachedAuth;

  const app: FirebaseApp = getApps().length ? getApps()[0] : initializeApp(firebaseConfig);
  const auth = getAuth(app);
  if (import.meta.env.VITE_FIREBASE_USE_EMULATOR === 'true' && !emulatorConnected) {
    connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true });
    emulatorConnected = true;
  }
  cachedAuth = auth;
  return auth;
}

export function subscribeFirebaseAuth(callback: (user: User | null) => void): () => void {
  const auth = getFirebaseAuthInstance();
  if (!auth) {
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(auth, callback);
}

export async function getFreshFirebaseIdToken(): Promise<string | null> {
  const auth = getFirebaseAuthInstance();
  if (!auth?.currentUser) return null;
  return auth.currentUser.getIdToken();
}

export async function signInWithEmail(email: string, password: string): Promise<void> {
  const auth = getFirebaseAuthInstance();
  if (!auth) throw new Error('Firebase Authentication is not configured.');
  await signInWithEmailAndPassword(auth, email, password);
}

export async function registerWithEmail(email: string, password: string): Promise<void> {
  const auth = getFirebaseAuthInstance();
  if (!auth) throw new Error('Firebase Authentication is not configured.');
  await createUserWithEmailAndPassword(auth, email, password);
}

export async function signInWithGooglePopup(): Promise<void> {
  const auth = getFirebaseAuthInstance();
  if (!auth) throw new Error('Firebase Authentication is not configured.');
  const provider = new GoogleAuthProvider();
  await signInWithPopup(auth, provider);
}

export async function sendFirebasePasswordReset(email: string): Promise<void> {
  const auth = getFirebaseAuthInstance();
  if (!auth) throw new Error('Firebase Authentication is not configured.');
  await sendPasswordResetEmail(auth, email);
}

export async function signOutFirebase(): Promise<void> {
  const auth = getFirebaseAuthInstance();
  if (!auth) return;
  await signOut(auth);
}
