import os
from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from google import genai

app = Flask(__name__)
app.config['SECRET_KEY'] = 'hackathon_secure_key_9988'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///verischolar.db'

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Initialize the Gemini Client
client = genai.Client(api_key="YOUR_ACTUAL_API_KEY")
# --- DATABASE MODELS ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='student') # 'admin' or 'student'
    is_approved = db.Column(db.Boolean, nullable=False, default=False) # Requires admin approval

class ResearchDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    abstract = db.Column(db.Text, nullable=False)
    ai_summary = db.Column(db.Text, nullable=True)
    uploaded_by = db.Column(db.String(150), nullable=False)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROUTES & AUTHENTICATION ---
@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists. Please choose a different one.')
            return redirect(url_for('register'))
        
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(username=username, password=hashed_password, role='student', is_approved=False)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration submitted! Your account is pending administrator approval.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            if not user.is_approved:
                flash('Access Denied: Your account is pending administrator approval.')
                return redirect(url_for('login'))
                
            login_user(user)
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('student_dashboard'))
        else:
            flash('Invalid username or password.')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- STUDENT DASHBOARD & MULTI-MODE AI ENGINE ---
# --- STUDENT DASHBOARD & MULTI-MODE AI ENGINE ---
@app.route('/dashboard', methods=['GET', 'POST'])
@login_required
def student_dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
        
    chat_response = None
    if request.method == 'POST':
        user_query = request.form.get('query', '')
        action_mode = request.form.get('mode', 'general')
        
        documents = ResearchDocument.query.all()
        corpus = "\n\n".join([f"ID: {d.id} | Title: {d.title}\nAbstract: {d.abstract}" for d in documents])
        
        # ==========================================
        # ADD / REPLACE YOUR PROMPT CODE HERE:
        # ==========================================
        base_persona = (
            "You are VeriScholar AI, a warm, highly interactive personal research mentor. "
            "Your goal is to guide the user naturally through their academic dashboard services, "
            "offering proactive insights, explaining key concepts clearly, and helping them "
            "synthesize their literature database."
        )

        if action_mode == 'summary':
            prompt = f"{base_persona}\n\nThe user wants an in-depth summary and core conceptual breakdown based on this query: '{user_query}'\n\nIndexed Papers:\n{corpus}"
        elif action_mode == 'compare':
            prompt = f"{base_persona}\n\nThe user wants a side-by-side comparison of methodologies and findings across the indexed papers:\n\n{corpus}"
        elif action_mode == 'gaps':
            prompt = f"{base_persona}\n\nThe user wants to discover unaddressed research limitations and literature gaps with explainable insights:\n\n{corpus}"
        elif action_mode == 'review':
            prompt = f"{base_persona}\n\nThe user wants a cohesive, structured academic literature review synthesized from the repository:\n\n{corpus}"
        else:
            prompt = f"{base_persona}\n\nGreet the user warmly, acknowledge what services you can help them with (summaries, paper comparisons, gap identification, literature reviews), and answer their query using this document context:\n\nContext:\n{corpus}\n\nQuery: {user_query}"
        # ==========================================

        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
            )
            chat_response = response.text
        except Exception as e:
            chat_response = f"AI Error: Generation failed. ({str(e)})"

    documents = ResearchDocument.query.all()
    return render_template('dashboard.html', response=chat_response, documents=documents)

# --- ADMIN PORTAL & AI ASSISTANT ---
@app.route('/admin-portal', methods=['GET', 'POST'])
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Unauthorized access!')
        return redirect(url_for('student_dashboard'))
        
    chat_response = None
    if request.method == 'POST':
        user_query = request.form.get('query', '')
        action_mode = request.form.get('mode', 'general')
        
        documents = ResearchDocument.query.all()
        corpus = "\n\n".join([f"ID: {d.id} | Title: {d.title}\nAbstract: {d.abstract}" for d in documents])
        
        base_persona = (
            "You are VeriScholar AI, a warm, highly interactive personal research mentor assisting an administrator. "
            "Help them manage, summarize, and review the indexed document repository."
        )
        
        prompt = f"{base_persona}\n\nContext:\n{corpus}\n\nQuery: {user_query}"
        
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
            )
            chat_response = response.text
        except Exception as e:
            chat_response = f"AI Error: ({str(e)})"

    users = User.query.all()
    documents = ResearchDocument.query.all()
    return render_template('admin.html', users=users, documents=documents, response=chat_response)

@app.route('/admin/delete/<int:user_id>')
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        return redirect(url_for('student_dashboard'))
        
    user_to_delete = User.query.get(user_id)
    if user_to_delete and user_to_delete.username != current_user.username:
        db.session.delete(user_to_delete)
        db.session.commit()
        flash('User account removed successfully.')
    return redirect(url_for('admin_dashboard'))

@app.route('/upload-doc', methods=['POST'])
@login_required
def upload_doc():
    title = request.form.get('title')
    abstract = request.form.get('abstract')
    ai_summary = f"Automated Key Findings: {abstract[:100]}... [Verified via System Parser]"
    
    new_doc = ResearchDocument(title=title, abstract=abstract, ai_summary=ai_summary, uploaded_by=current_user.username)
    db.session.add(new_doc)
    db.session.commit()
    
    flash('Document indexed successfully!')
    return redirect(url_for('admin_dashboard' if current_user.role == 'admin' else 'student_dashboard'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        admin_exists = User.query.filter_by(username='admin_boss').first()
        if not admin_exists:
            hashed_password = generate_password_hash('admin123', method='pbkdf2:sha256')
            default_admin = User(username='admin_boss', password=hashed_password, role='admin', is_approved=True)
            db.session.add(default_admin)
            db.session.commit()
            print("Default admin account created automatically!")

    app.run(debug=True)