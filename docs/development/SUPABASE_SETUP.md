# Set up Supabase Auth for MediaMark on Windows

### Enable Google once for the project

1. In Google Auth Platform, configure the consent screen and create a **Web application** OAuth client. If the app is in testing, add the intended Google accounts as test users. In the client's **Authorized redirect URIs** add `https://xvnmljaiyyxhspbohtwj.supabase.co/auth/v1/callback`. [Supabase Google setup](https://supabase.com/docs/guides/auth/social-sign-in/auth-google)
2. In [Supabase Google provider settings](https://supabase.com/dashboard/project/xvnmljaiyyxhspbohtwj/auth/providers?provider=Google), enable Google and enter the Web client ID and secret there. Keep the secret in the dashboard.
3. In [Supabase URL Configuration](https://supabase.com/dashboard/project/xvnmljaiyyxhspbohtwj/auth/url-configuration), add this **Redirect URL** alongside the existing entries. The wildcard matches the single random path segment for the current attempt. [Supabase redirect URL syntax](https://supabase.com/docs/guides/auth/redirect-urls)

    ```text
    http://127.0.0.1:43873/auth/callback/*
    ```

4. Open MediaMark on Windows, choose **Continue with Google**, and finish in the browser. Check that MediaMark returns you to the workspace. Close and relaunch to check that the welcome screen offers to continue with the saved account.
