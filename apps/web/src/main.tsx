import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { Toaster } from 'sonner'
import App from './App'
import { ApiError } from './api/client'
import { TooltipProvider } from './components/ui/tooltip'
import './index.css'
import { applyTheme, useUI } from './stores/ui'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
      retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
    },
  },
})

applyTheme(useUI.getState().theme)
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => useUI.getState().theme === 'system' && applyTheme('system'))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
        <Toaster position="bottom-right" toastOptions={{ className: '!bg-surface !text-foreground !border-border !text-[13px]' }} />
      </TooltipProvider>
    </QueryClientProvider>
  </StrictMode>,
)
