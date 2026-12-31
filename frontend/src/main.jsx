import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { Analytics } from '@vercel/analytics/react';
import './index.css';
import './lib/authSession.js';
import { IS_DEMO_COMPANY } from './lib/demoCompany.js';
import App from './App.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <App />
      {!IS_DEMO_COMPANY && <Analytics />}
    </BrowserRouter>
  </StrictMode>,
);
