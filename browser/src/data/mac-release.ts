import releaseRecord from "./mac-release-record.json";

type MacReleaseState = "pending-notarization" | "available";

interface MacReleaseVerification {
  developerIdSigned: boolean;
  hardenedRuntime: boolean;
  notarized: boolean;
  stapled: boolean;
  gatekeeperAccepted: boolean;
  checksumVerified: boolean;
}

export interface MacReleaseRecord {
  product: string;
  platform: "macOS";
  architecture: "Apple Silicon";
  version: string;
  build: string;
  minimumMacOS: string;
  recordUpdated: string;
  state: MacReleaseState;
  artifactURL: string | null;
  sha256: string | null;
  verification: MacReleaseVerification;
}

export const macReleaseRecord = releaseRecord as MacReleaseRecord;
