import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import {
  activateDemoSession,
  fetchBranches,
  fetchDemoStatus,
  getApiBaseUrl,
} from '../lib/api';
import type { BranchSummary, DemoRole, DemoStatusResponse } from '../types/api';

const SESSION_TOKEN_STORAGE_KEY = 'derwigo_demo_session_token';
const ROLE_STORAGE_KEY = 'derwigo_demo_role';
const BRANCH_STORAGE_KEY = 'derwigo_demo_branch_id';

const DEFAULT_DEMO_STATUS: DemoStatusResponse = {
  session_active: false,
  session_runs_used: 0,
  session_runs_limit: 5,
  daily_runs_used: 0,
  daily_runs_limit: 40,
  cooldown_remaining_seconds: 0,
  replay_mode: false,
};

type BranchesState =
  | { status: 'loading' }
  | { status: 'ready'; items: BranchSummary[] }
  | { status: 'error'; message: string };

interface DemoSessionContextValue {
  sessionToken: string | null;
  demoStatus: DemoStatusResponse;
  isActivating: boolean;
  activationError: string | null;
  role: DemoRole;
  selectedBranchId: string | null;
  selectedBranch: BranchSummary | null;
  branchesState: BranchesState;
  branches: BranchSummary[];
  activateDemo: () => Promise<void>;
  retryBranches: () => Promise<void>;
  switchToManager: () => void;
  switchToKitchen: (branchId: string) => void;
}

const DemoSessionContext = createContext<DemoSessionContextValue | null>(null);

function readStoredRole(): DemoRole {
  const saved = window.sessionStorage.getItem(ROLE_STORAGE_KEY);
  return saved === 'KITCHEN_HEAD' ? 'KITCHEN_HEAD' : 'MANAGER';
}

export function DemoSessionProvider({ children }: { children: ReactNode }) {
  const apiBaseUrl = getApiBaseUrl();

  const [sessionToken, setSessionToken] = useState<string | null>(() =>
    window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY),
  );
  const [demoStatus, setDemoStatus] = useState<DemoStatusResponse>(DEFAULT_DEMO_STATUS);
  const [isActivating, setIsActivating] = useState(false);
  const [activationError, setActivationError] = useState<string | null>(null);

  const [role, setRole] = useState<DemoRole>(() => readStoredRole());
  const [selectedBranchId, setSelectedBranchId] = useState<string | null>(() =>
    window.sessionStorage.getItem(BRANCH_STORAGE_KEY),
  );
  const [branchesState, setBranchesState] = useState<BranchesState>({
    status: 'loading',
  });

  const loadBranches = useCallback(async () => {
    setBranchesState({ status: 'loading' });
    const result = await fetchBranches(apiBaseUrl);
    if (!result.ok) {
      setBranchesState({ status: 'error', message: result.message });
      return;
    }

    setBranchesState({ status: 'ready', items: result.data });
    setSelectedBranchId((prev) => {
      if (result.data.length === 0) {
        window.sessionStorage.removeItem(BRANCH_STORAGE_KEY);
        return null;
      }
      const isValidPrev = prev && result.data.some((branch) => branch.id === prev);
      const nextId = isValidPrev ? prev : result.data[0].id;
      window.sessionStorage.setItem(BRANCH_STORAGE_KEY, nextId);
      return nextId;
    });
  }, [apiBaseUrl]);

  useEffect(() => {
    void loadBranches();
  }, [loadBranches]);

  useEffect(() => {
    let active = true;
    const storedToken = window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY);
    if (!storedToken) {
      return () => {
        active = false;
      };
    }

    const syncInitialStatus = async () => {
      const status = await fetchDemoStatus(storedToken, apiBaseUrl);
      if (!active) {
        return;
      }
      if (!status || !status.session_active) {
        window.sessionStorage.removeItem(SESSION_TOKEN_STORAGE_KEY);
        setSessionToken(null);
        setDemoStatus(DEFAULT_DEMO_STATUS);
        return;
      }
      setDemoStatus(status);
    };

    void syncInitialStatus();
    return () => {
      active = false;
    };
  }, [apiBaseUrl]);

  const activateDemo = useCallback(async () => {
    setIsActivating(true);
    setActivationError(null);
    const result = await activateDemoSession(apiBaseUrl);
    setIsActivating(false);

    if (!result.ok) {
      setActivationError(result.message);
      return;
    }

    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, result.data.session_token);
    setSessionToken(result.data.session_token);
    setDemoStatus(result.data.status);
  }, [apiBaseUrl]);

  const switchToManager = useCallback(() => {
    setRole('MANAGER');
    window.sessionStorage.setItem(ROLE_STORAGE_KEY, 'MANAGER');
  }, []);

  const switchToKitchen = useCallback((branchId: string) => {
    setRole('KITCHEN_HEAD');
    setSelectedBranchId(branchId);
    window.sessionStorage.setItem(ROLE_STORAGE_KEY, 'KITCHEN_HEAD');
    window.sessionStorage.setItem(BRANCH_STORAGE_KEY, branchId);
  }, []);

  const branches = useMemo(
    () => (branchesState.status === 'ready' ? branchesState.items : []),
    [branchesState],
  );

  const selectedBranch = useMemo(() => {
    if (branches.length === 0) {
      return null;
    }
    return branches.find((branch) => branch.id === selectedBranchId) ?? branches[0];
  }, [branches, selectedBranchId]);

  const value = useMemo<DemoSessionContextValue>(
    () => ({
      sessionToken,
      demoStatus,
      isActivating,
      activationError,
      role,
      selectedBranchId,
      selectedBranch,
      branchesState,
      branches,
      activateDemo,
      retryBranches: loadBranches,
      switchToManager,
      switchToKitchen,
    }),
    [
      sessionToken,
      demoStatus,
      isActivating,
      activationError,
      role,
      selectedBranchId,
      selectedBranch,
      branchesState,
      branches,
      activateDemo,
      loadBranches,
      switchToManager,
      switchToKitchen,
    ],
  );

  return (
    <DemoSessionContext.Provider value={value}>
      {children}
    </DemoSessionContext.Provider>
  );
}

export function useDemoSession(): DemoSessionContextValue {
  const ctx = useContext(DemoSessionContext);
  if (!ctx) {
    throw new Error('useDemoSession must be used within DemoSessionProvider');
  }
  return ctx;
}
