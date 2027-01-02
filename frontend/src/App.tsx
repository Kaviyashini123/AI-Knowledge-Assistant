import AppLayout from './components/layout/AppLayout'

import {
  ThemeProvider,
} from './context/ThemeContext'

import {
  SettingsProvider,
} from './context/SettingsContext'

export default function App() {
  return (
    <ThemeProvider>
      <SettingsProvider>
        <AppLayout />
      </SettingsProvider>
    </ThemeProvider>
  )
}