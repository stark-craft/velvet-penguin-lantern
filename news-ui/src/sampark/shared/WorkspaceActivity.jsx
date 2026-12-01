import { createContext, useContext } from 'react';

// Default active preserves standalone component behaviour.
export const WorkspaceActivity = createContext(true);
export const useWorkspaceActive = () => useContext(WorkspaceActivity);
