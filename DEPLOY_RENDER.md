# Deploying Gym Tracker on Render

This project is a Flask app that runs with:

```bash
gunicorn app:app
```

## 1. Before you start

You need:

- a GitHub account
- a Render account
- this project folder on your computer

## 2. Test locally first

From this folder:

```bash
cd /Users/joshuascotti/Documents/Playground
python3 -m pip install -r requirements.txt
python3 app.py
```

Then open:

```text
http://127.0.0.1:5000
```

## 3. Push the project to GitHub

If this folder has not been connected to your GitHub repo yet:

```bash
cd /Users/joshuascotti/Documents/Playground
git add .
git commit -m "Prepare gym tracker for Render deployment"
```

Then create an empty GitHub repository and connect it:

```bash
git remote add origin YOUR_GITHUB_REPO_URL
git branch -M main
git push -u origin main
```

If a remote already exists:

```bash
git push
```

## 4. Create a PostgreSQL database on Render

1. Log in to Render.
2. Click `New +`.
3. Choose `PostgreSQL`.
4. Pick a database name, for example `gym-tracker-db`.
5. Choose a region close to you.
6. Choose the plan you want.
7. Click `Create Database`.

When it is created, Render will show connection details.

The important one is:

- `External Database URL`

You will use that as `DATABASE_URL`.

## 5. Create the web service on Render

1. In Render, click `New +`.
2. Choose `Web Service`.
3. Connect your GitHub account if prompted.
4. Select the repository for this project.
5. Fill in the setup like this:

- `Name`: `gym-tracker` or any name you want
- `Environment`: `Python 3`
- `Build Command`: `pip install -r requirements.txt`
- `Start Command`: `gunicorn app:app`

## 6. Add environment variables

In the Render web service settings, add:

- `DATABASE_URL`
- `SECRET_KEY`

For `DATABASE_URL`:

- paste the `External Database URL` from your Render PostgreSQL database

For `SECRET_KEY`:

- use a long private random value
- example:

```text
change-this-to-a-long-random-secret-key-12345
```

## 7. Deploy

After saving those settings, Render will build and deploy the app.

Once deployment finishes, Render gives you a public URL like:

```text
https://your-app-name.onrender.com
```

That is the website link you can open on your computer or phone and share with other users.

## 8. How syncing works

When the app is deployed:

- all users access the same website URL
- all workout data is stored in the shared PostgreSQL database
- Josh data stays with Josh
- Harry data stays with Harry
- Compare works across users because both accounts are in the same hosted database

## 9. How to update the live website later

Any time you change the code:

```bash
cd /Users/joshuascotti/Documents/Playground
git add .
git commit -m "Describe your change"
git push
```

Render will redeploy from GitHub, and the live website updates.

Your real hosted database data should remain in place as long as you do not delete or reset the database.
