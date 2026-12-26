export const dynamic = 'force-dynamic';

import { StudentProvider } from "@/lib/useStudent";
import { AccountBoundary } from "@/components/nav/AccountBoundary";

export default function RoutesLayout({ children }: { children: React.ReactNode }) {
  return <StudentProvider><AccountBoundary>{children}</AccountBoundary></StudentProvider>;
}
