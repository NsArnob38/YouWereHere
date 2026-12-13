type YouTubeGrant = {
  port: number;
  extension_id: string;
  token: string;
  device_id: string;
  connector_instance_id: string;
};

type YouTubeSessionGrant = YouTubeGrant & { lease: string };

type YouTubeObservation = {
  kind: "youtube-observation";
  event: "snapshot" | "play" | "pause" | "seek" | "heartbeat" | "disconnect";
  video: string;
  title?: string;
  channel?: string;
  category?: string;
  eventId: string;
  lease: string;
  session: string;
  sequence: number;
  elapsed: number;
  occurred: string;
  position: number | null;
  duration: number | null;
  rate: number;
  state: "playing" | "paused" | "disconnected";
};
