/**
 * Turn on together with the real masking. The upload still sends the original file, so while this
 * is off the home page makes no promise about personal data.
 *
 * To see the new home page before that, set NEXT_PUBLIC_PROTECTION_READY=true and start `pnpm dev`.
 */
export const PROTECTION_READY = process.env.NEXT_PUBLIC_PROTECTION_READY === "true"
