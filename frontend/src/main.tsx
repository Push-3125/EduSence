import {createRoot} from 'react-dom/client';
import App from './App.tsx';
import { initAppearance } from './lib/appearance';
import './index.css';
import 'katex/dist/katex.min.css';

initAppearance();

createRoot(document.getElementById('root')!).render(<App />);
