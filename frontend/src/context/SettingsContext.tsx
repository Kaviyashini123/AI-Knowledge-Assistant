import {
  createContext,
  useContext,
  useEffect,
  useState,
} from 'react'

import type { ReactNode } from 'react'
import type { ChatMode } from '../types/chat'

interface WorkspaceSettings {
  chatMode: ChatMode
  enableMemory: boolean
}

interface SettingsContextType {
  settings: WorkspaceSettings
  setChatMode: (mode: ChatMode) => void
  setEnableMemory: (enabled: boolean) => void
  resetSettings: () => void
}

const STORAGE_KEY = 'nexus-workspace-settings'

const DEFAULT_SETTINGS: WorkspaceSettings = {
  chatMode: 'auto',
  enableMemory: true,
}

const SettingsContext = createContext<
  SettingsContextType | undefined
>(undefined)

function loadSettings(): WorkspaceSettings {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)

    if (!stored) {
      return { ...DEFAULT_SETTINGS }
    }

    const parsed = JSON.parse(stored)

    const chatMode: ChatMode =
      parsed.chatMode === 'auto' ||
      parsed.chatMode === 'general' ||
      parsed.chatMode === 'rag'
        ? parsed.chatMode
        : DEFAULT_SETTINGS.chatMode

    const enableMemory =
      chatMode === 'auto' &&
      (
        typeof parsed.enableMemory === 'boolean'
          ? parsed.enableMemory
          : DEFAULT_SETTINGS.enableMemory
      )

    return {
      chatMode,
      enableMemory,
    }

  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

export function SettingsProvider({
  children,
}: {
  children: ReactNode
}) {
  const [settings, setSettings] =
    useState<WorkspaceSettings>(loadSettings)

  // Persist workspace preferences.

  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(settings),
      )
    } catch {
      // Keep settings available for the current session
      // if browser storage is unavailable.
    }
  }, [settings])

  // Change AI response mode.

  const setChatMode = (mode: ChatMode) => {
    setSettings(previous => ({
      ...previous,
      chatMode: mode,
      enableMemory:
        mode === 'auto'
          ? previous.enableMemory
          : false,
    }))
  }

  // Memory is supported only in Agentic mode.

  const setEnableMemory = (enabled: boolean) => {
    setSettings(previous => ({
      ...previous,
      enableMemory:
        previous.chatMode === 'auto'
          ? enabled
          : false,
    }))
  }

  // Restore default workspace preferences.

  const resetSettings = () => {
    setSettings({ ...DEFAULT_SETTINGS })
  }

  return (
    <SettingsContext.Provider
      value={{
        settings,
        setChatMode,
        setEnableMemory,
        resetSettings,
      }}
    >
      {children}
    </SettingsContext.Provider>
  )
}

export function useSettings() {
  const context = useContext(SettingsContext)

  if (!context) {
    throw new Error(
      'useSettings must be used within SettingsProvider',
    )
  }

  return context
}