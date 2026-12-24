import {createRoot} from 'react-dom/client';
import App from './App.tsx';
import './index.css';
import { ensureBackendReady } from './services/backendStatus';

void ensureBackendReady();
createRoot(document.getElementById('root')!).render(<App />);
