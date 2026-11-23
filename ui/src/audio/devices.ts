/** Browser input-device enumeration (labels need a permission probe). */

import { t } from "../i18n/t";

export interface InputDevice {
  deviceId: string;
  label: string;
}

export async function listInputDevices(): Promise<InputDevice[]> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    return devices
      .filter((device) => device.kind === "audioinput")
      .map((device, index) => ({
        deviceId: device.deviceId,
        label: device.label || t("sim.deviceFallback", { index: index + 1 }),
      }));
  } finally {
    for (const track of stream.getTracks()) track.stop();
  }
}
