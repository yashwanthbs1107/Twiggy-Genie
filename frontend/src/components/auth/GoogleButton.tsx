import { GoogleLogin } from '@react-oauth/google'

interface GoogleButtonProps {
  onCredential: (credential: string) => void
  onError: () => void
}

export default function GoogleButton({
  onCredential,
  onError,
}: GoogleButtonProps) {
  // Google only accepts a width in pixels, up to 400. The form has 20px margins.
  const width = Math.min(400, document.documentElement.clientWidth - 40)

  return (
    <div className="google-button">
      <GoogleLogin
        onSuccess={(response) => {
          if (response.credential) {
            onCredential(response.credential)
          } else {
            onError()
          }
        }}
        onError={onError}
        theme="outline"
        size="large"
        text="continue_with"
        shape="rectangular"
        width={width}
      />
    </div>
  )
}
