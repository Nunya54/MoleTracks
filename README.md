# Team Tasks (Flask)

Quick minimal Flask app to track team tasks, who is assigned, mark done with comments, and view recent activity.

Run locally:

```powershell
python -m pip install -r requirements.txt
python create_db.py
python app.py
```

Open http://localhost:5000

Free hosting options (pick one):
- Railway: create a new Python service and deploy this repo. Set `PORT` and `SECRET_KEY` if needed.
- PythonAnywhere: upload files, create a web app pointing to `app.py`.
- Render / Fly.io / other: most accept a `gunicorn` start; add a `Procfile` if needed.
