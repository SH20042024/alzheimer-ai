# app.py
import os
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ------------------------
# Configuration
# ------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.config['SECRET_KEY'] = 'alzheimerai_secret_key_2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:123456123456@localhost/alzheimer_db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

# ------------------------
# Extensions
# ------------------------
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# ------------------------
# TensorFlow (demo simple)
# ------------------------
TENSORFLOW_AVAILABLE = False
model = None
CLASSES = ['MildDemented', 'ModerateDemented','NonDemented', 'VeryMildDemented']

try:
    import tensorflow as tf
    from tensorflow.keras.preprocessing import image
    import numpy as np
    TENSORFLOW_AVAILABLE = True
    MODEL_PATH = os.path.join(BASE_DIR, 'models', 'meilleur_model.h5')
    if os.path.exists(MODEL_PATH):
        try:
            model = tf.keras.models.load_model(MODEL_PATH)
            print("Modèle chargé ✅ :", MODEL_PATH)
        except Exception as e:
            print("Erreur chargement modèle:", e)
            model = None
except Exception as e:
    print("TensorFlow non disponible :", e)
    TENSORFLOW_AVAILABLE = False
    model = None

# ------------------------
# Models SQLAlchemy
# ------------------------
# ------------------------
# Models SQLAlchemy
# ------------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    user_type = db.Column(db.String(20), nullable=False)  # 'patient' or 'doctor'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, unique=True)
    date_of_birth = db.Column(db.Date, nullable=False)
    phone = db.Column(db.String(20))
    medical_history = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref=db.backref('patient_profile', uselist=False))

class Doctor(db.Model):
    __tablename__ = "doctor"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, unique=True)
    license_number = db.Column(db.String(50), unique=True, nullable=False)
    specialization = db.Column(db.String(100), nullable=False)
    hospital = db.Column(db.String(100))     
    experience_years = db.Column(db.Integer, default=0)
    phone = db.Column(db.String(20))             
    address = db.Column(db.String(200))         
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref=db.backref('doctor_profile', uselist=False))

class Analysis(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    analysis_date = db.Column(db.DateTime, default=datetime.utcnow)
    analysis_type = db.Column(db.String(50))
    risk_level = db.Column(db.String(20))
    risk_percentage = db.Column(db.Float)
    file_path = db.Column(db.String(200))
    patient = db.relationship('User', backref='analyses')

# AJOUTEZ LE MODÈLE APPOINTMENT ICI
class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    appointment_date = db.Column(db.Date, nullable=False)
    appointment_time = db.Column(db.Time, nullable=False)
    reason = db.Column(db.Text)
    status = db.Column(db.String(20), default='scheduled')  # scheduled, confirmed, cancelled, completed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient = db.relationship('User', foreign_keys=[patient_id], backref='patient_appointments')
    doctor = db.relationship('User', foreign_keys=[doctor_id], backref='doctor_appointments')
# ------------------------
# Login Manager
# ------------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ------------------------
# Décorateurs
# ------------------------
def patient_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.user_type != 'patient':
            flash('Accès réservé aux patients', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def doctor_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.user_type != 'doctor':
            flash('Accès réservé aux médecins', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

# ------------------------
# Helpers
# ------------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

# ------------------------
# Routes
# ------------------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        if current_user.user_type == 'patient':
            return redirect(url_for('patient_dashboard'))
        else:
            return redirect(url_for('doctor_dashboard'))
    
    if request.method=='POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user_type = request.form.get('user_type')
        
        if not user_type:
            flash('Veuillez sélectionner un type d\'utilisateur', 'error')
            return render_template('login.html')
        
        user = User.query.filter_by(email=email, user_type=user_type).first()
        if user and check_password_hash(user.password,password):
            login_user(user)
            if user_type == 'patient':
                return redirect(url_for('patient_dashboard'))
            else:
                return redirect(url_for('doctor_dashboard'))
        flash('Email ou mot de passe incorrect','error')
    return render_template('login.html')

@app.route('/register_patient', methods=['GET','POST'])
def register_patient():
    if request.method=='POST':
        email = request.form.get('email')
        password = request.form.get('password')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        dob = request.form.get('date_of_birth')
        phone = request.form.get('phone','')
        history = request.form.get('medical_history','')
        
        if User.query.filter_by(email=email).first():
            flash('Email déjà utilisé','error')
            return redirect(url_for('register_patient'))
        
        user = User(
            email=email,
            password=generate_password_hash(password),
            first_name=first_name,
            last_name=last_name,
            user_type='patient'
        )
        db.session.add(user)
        db.session.commit()
        
        patient = Patient(
            user_id=user.id,
            date_of_birth=datetime.strptime(dob,'%Y-%m-%d').date(),
            phone=phone,
            medical_history=history
        )
        db.session.add(patient)
        db.session.commit()
        
        flash('Inscription réussie!','success')
        return redirect(url_for('login'))
    return render_template('register_patient.html')

@app.route('/register_doctor', methods=['GET','POST'])
def register_doctor():
    if request.method=='POST':
        email = request.form.get('email')
        password = request.form.get('password')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        license_number = request.form.get('license_number')
        specialization = request.form.get('specialization')
        hospital = request.form.get('hospital', '')
        experience_years = request.form.get('experience_years', 0, type=int)
        
        # Validation des champs
        if User.query.filter_by(email=email).first():
            flash('Email déjà utilisé', 'error')
            return redirect(url_for('register_doctor'))
            
        if Doctor.query.filter_by(license_number=license_number).first():
            flash('Numéro de licence déjà utilisé', 'error')
            return redirect(url_for('register_doctor'))
        
        # Création de l'utilisateur
        user = User(
            email=email,
            password=generate_password_hash(password),
            first_name=first_name,
            last_name=last_name,
            user_type='doctor'
        )
        db.session.add(user)
        db.session.commit()
        
        # Création du profil médecin
        doctor = Doctor(
            user_id=user.id,
            license_number=license_number,
            specialization=specialization,
            hospital=hospital,
            experience_years=experience_years
        )
        db.session.add(doctor)
        db.session.commit()
        
        flash('Inscription médecin réussie!', 'success')
        return redirect(url_for('login'))
    
    return render_template('register_doctor.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnexion réussie','success')
    return redirect(url_for('index'))

@app.route('/patient/dashboard', methods=['GET','POST'])
@login_required
@patient_required
def patient_dashboard():
    prediction_result = None
    if request.method=='POST':
        file = request.files['file']
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            saved_name = f"{timestamp}_{filename}"
            saved_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_name)
            file.save(saved_path)
            
            # prédiction avec modèle si disponible
            if model:
                img = image.load_img(saved_path, target_size=(224,224))
                x = image.img_to_array(img) / 255.0
                x = np.expand_dims(x, axis=0)
                preds = model.predict(x)[0]
                idx = int(preds.argmax())
                confidence = float(preds[idx])
                label = CLASSES[idx]
            else:
                # prédiction "demo" si pas de modèle
                size = os.path.getsize(saved_path)
                idx = int(size % len(CLASSES))
                label = CLASSES[idx]
                confidence = 0.6 + (size % 40)/100.0
            
            prediction_result = {'label': label, 'confidence': confidence}
            
            # enregistrer l'analyse
            a = Analysis(
                patient_id=current_user.id,
                analysis_type='IRM',
                risk_level=label,
                risk_percentage=confidence*100,
                file_path=os.path.relpath(saved_path)
            )
            db.session.add(a)
            db.session.commit()
    
    # récupérer toutes les analyses du patient
    analyses = Analysis.query.filter_by(patient_id=current_user.id).order_by(Analysis.analysis_date.desc()).all()
    
    # compter les rendez-vous à venir
    upcoming_appointments_count = Appointment.query.filter_by(
        patient_id=current_user.id
    ).filter(
        Appointment.appointment_date >= datetime.now().date(),
        Appointment.status.in_(['scheduled', 'confirmed'])
    ).count()
    
    # récupérer les prochains rendez-vous (pour affichage)
    upcoming_appointments = Appointment.query.filter_by(
        patient_id=current_user.id
    ).filter(
        Appointment.appointment_date >= datetime.now().date(),
        Appointment.status.in_(['scheduled', 'confirmed'])
    ).order_by(
        Appointment.appointment_date, 
        Appointment.appointment_time
    ).limit(3).all()
    
    return render_template(
        'patient_dashboard.html',
        prediction=prediction_result,
        analyses=analyses,
        upcoming_appointments_count=upcoming_appointments_count,
        upcoming_appointments=upcoming_appointments,
        current_user=current_user
    )

@app.route('/doctor/dashboard')
@login_required
@doctor_required
def doctor_dashboard():
    # Récupérer les informations du médecin
    doctor_profile = current_user.doctor_profile
    
    # Statistiques (pour l'instant en dur, à adapter avec vos vraies données)
    stats = {
        'normal': 45,
        'mild': 23,
        'moderate': 12
    }
    
    return render_template(
        'doctor_dashboard.html',
        current_user=current_user,
        patient_count=15,  # À remplacer par vraies données
        analysis_count=80,  # À remplacer par vraies données
        experience_years=doctor_profile.experience_years,
        stats=stats
    )
# ------------------------
# GESTION DES PATIENTS
# ------------------------

@app.route('/doctor/patients')
@login_required
@doctor_required
def doctor_patients():
    """Liste de tous les patients avec leurs analyses"""
    patients = Patient.query.all()
    patient_data = []
    
    for patient in patients:
        user = patient.user
        analyses = Analysis.query.filter_by(patient_id=user.id).all()
        last_analysis = analyses[-1] if analyses else None
        
        patient_data.append({
            'user': user,
            'profile': patient,
            'analysis_count': len(analyses),
            'last_analysis': last_analysis
        })
    
    return render_template('doctor_patients.html',
                         patients=patient_data,
                         current_user=current_user)

@app.route('/doctor/patient/<int:patient_id>')
@login_required
@doctor_required
def doctor_patient_detail(patient_id):
    """Détail complet d'un patient"""
    patient_user = User.query.get_or_404(patient_id)
    patient_profile = Patient.query.filter_by(user_id=patient_id).first_or_404()
    analyses = Analysis.query.filter_by(patient_id=patient_id).order_by(Analysis.analysis_date.desc()).all()
    
    # Calcul de l'âge
    def calculate_age(born):
        today = datetime.today()
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    
    return render_template('doctor_patient_detail.html',
                         patient_user=patient_user,
                         patient_profile=patient_profile,
                         analyses=analyses,
                         calculate_age=calculate_age,
                         current_user=current_user)

@app.route('/doctor/analysis/<int:analysis_id>')
@login_required
@doctor_required
def doctor_analysis_detail(analysis_id):
    """Détail d'une analyse spécifique"""
    analysis = Analysis.query.get_or_404(analysis_id)
    patient = User.query.get(analysis.patient_id)
    patient_profile = Patient.query.filter_by(user_id=analysis.patient_id).first()
    
    return render_template('doctor_analysis_detail.html',
                         analysis=analysis,
                         patient=patient,
                         patient_profile=patient_profile,
                         current_user=current_user)


# SYSTÈME D'URGENCE
# ------------------------

@app.route('/doctor/urgent_cases')
@login_required
@doctor_required
def urgent_cases():
    """Cas nécessitant une attention urgente"""
    # Récupérer les analyses à risque modéré ou élevé
    urgent_analyses = Analysis.query.filter(
        Analysis.risk_level.in_(['ModerateDemented', 'MildDemented'])
    ).order_by(Analysis.analysis_date.desc()).all()
    
    # Préparer les données pour l'affichage
    cases = []
    for analysis in urgent_analyses:
        patient = User.query.get(analysis.patient_id)
        patient_profile = Patient.query.filter_by(user_id=analysis.patient_id).first()
        
        if patient and patient_profile:
            cases.append({
                'analysis': analysis,
                'patient': patient,
                'profile': patient_profile
            })
    
    return render_template('doctor_urgent_cases.html', 
                         urgent_cases=cases,
                         current_user=current_user)

@app.route('/doctor/contact_patient/<int:patient_id>', methods=['POST'])
@login_required
@doctor_required
def contact_patient(patient_id):
    """Contacter un patient (urgence ou normal)"""
    patient = User.query.get_or_404(patient_id)
    message = request.form.get('message', '')
    urgency_type = request.form.get('urgency_type', 'normal')
    
    # Log du contact (à remplacer par envoi réel d'email/SMS)
    print(f"📞 Contact avec {patient.first_name} {patient.last_name}")
    print(f"📧 Email: {patient.email}")
    print(f"🚨 Type: {urgency_type}")
    print(f"💬 Message: {message}")
    
    # Marquer la dernière analyse comme traitée si urgence
    if urgency_type != 'normal':
        last_analysis = Analysis.query.filter_by(patient_id=patient_id).order_by(Analysis.analysis_date.desc()).first()
        if last_analysis:
            last_analysis.needs_attention = True
            db.session.commit()
    
    flash(f'Patient {patient.first_name} {patient.last_name} contacté avec succès', 'success')
    
    # Redirection selon l'origine
    if request.referrer and 'urgent_cases' in request.referrer:
        return redirect(url_for('urgent_cases'))
    else:
        return redirect(url_for('doctor_patients'))
# ------------------------
# ANALYSE AVANCÉE
# ------------------------

@app.route('/doctor/statistics')
@login_required
@doctor_required
def doctor_statistics():
    """Statistiques avancées pour le médecin"""
    # Statistiques générales
    total_patients = Patient.query.count()
    total_analyses = Analysis.query.count()
    
    # Répartition par niveau de risque
    risk_stats = db.session.query(
        Analysis.risk_level,
        db.func.count(Analysis.id)
    ).group_by(Analysis.risk_level).all()
    
    # Analyses par mois (derniers 6 mois)
    six_months_ago = datetime.now() - timedelta(days=180)
    monthly_stats = db.session.query(
        db.func.strftime('%Y-%m', Analysis.analysis_date),
        db.func.count(Analysis.id)
    ).filter(Analysis.analysis_date >= six_months_ago)\
     .group_by(db.func.strftime('%Y-%m', Analysis.analysis_date))\
     .order_by(db.func.strftime('%Y-%m', Analysis.analysis_date)).all()
    
    return render_template('doctor_statistics.html',
                         total_patients=total_patients,
                         total_analyses=total_analyses,
                         risk_stats=dict(risk_stats),
                         monthly_stats=monthly_stats,
                         current_user=current_user)

@app.route('/doctor/compare_analyses')
@login_required
@doctor_required
def compare_analyses():
    """Comparaison d'analyses pour un patient"""
    patient_id = request.args.get('patient_id')
    
    if patient_id:
        analyses = Analysis.query.filter_by(patient_id=patient_id)\
                               .order_by(Analysis.analysis_date.asc()).all()
        patient = User.query.get(patient_id)
    else:
        analyses = []
        patient = None
    
    return render_template('doctor_compare.html',
                         analyses=analyses,
                         patient=patient,
                         current_user=current_user)
# ------------------------
# COMMUNICATION
# ------------------------

@app.route('/doctor/messages')
@login_required
@doctor_required
def doctor_messages():
    """Messagerie du médecin"""
    # Récupérer les conversations (à implémenter avec un modèle Message)
    conversations = []  # Placeholder
    
    return render_template('doctor_messages.html',
                         conversations=conversations,
                         current_user=current_user)

@app.route('/doctor/send_message/<int:patient_id>', methods=['POST'])
@login_required
@doctor_required
def send_message(patient_id):
    """Envoyer un message à un patient"""
    patient = User.query.get_or_404(patient_id)
    message_content = request.form.get('message')
    message_type = request.form.get('type', 'advice')
    
    # Ici, vous intégrerez votre système de messagerie
    print(f"💌 Message à {patient.first_name}: {message_content}")
    
    flash('Message envoyé avec succès', 'success')
    return redirect(url_for('doctor_patient_detail', patient_id=patient_id))
# ------------------------
# VALIDATION IA
# ------------------------

@app.route('/doctor/validate_analysis/<int:analysis_id>', methods=['POST'])
@login_required
@doctor_required
def validate_analysis(analysis_id):
    """Valider ou corriger une analyse IA"""
    analysis = Analysis.query.get_or_404(analysis_id)
    action = request.form.get('action')
    doctor_notes = request.form.get('doctor_notes', '')
    
    if action == 'confirm':
        analysis.doctor_validated = True
        analysis.doctor_notes = doctor_notes
        flash('Analyse confirmée avec succès', 'success')
    elif action == 'correct':
        corrected_risk = request.form.get('corrected_risk')
        analysis.risk_level = corrected_risk
        analysis.doctor_validated = True
        analysis.doctor_notes = f"Corrigé par le médecin: {doctor_notes}"
        flash('Analyse corrigée avec succès', 'success')
    
    analysis.validation_date = datetime.utcnow()
    analysis.validated_by = current_user.id
    db.session.commit()
    
    return redirect(url_for('doctor_analysis_detail', analysis_id=analysis_id))

@app.route('/doctor/pending_validations')
@login_required
@doctor_required
def pending_validations():
    """Analyses en attente de validation"""
    pending_analyses = Analysis.query.filter_by(doctor_validated=False).all()
    
    analyses_data = []
    for analysis in pending_analyses:
        patient = User.query.get(analysis.patient_id)
        analyses_data.append({
            'analysis': analysis,
            'patient': patient
        })
    
    return render_template('doctor_validations.html',
                         pending_analyses=analyses_data,
                         current_user=current_user)
# ------------------------
# PLANNING & RENDEZ-VOUS
# ------------------------

@app.route('/doctor/appointments')
@login_required
@doctor_required
def doctor_appointments():
    """Gestion des rendez-vous"""
    # Récupérer les rendez-vous (à implémenter avec un modèle Appointment)
    appointments = []  # Placeholder
    
    return render_template('doctor_appointments.html',
                         appointments=appointments,
                         current_user=current_user)

@app.route('/doctor/schedule_appointment', methods=['POST'])
@login_required
@doctor_required
def schedule_appointment():
    """Planifier un rendez-vous"""
    patient_id = request.form.get('patient_id')
    appointment_date = request.form.get('appointment_date')
    appointment_time = request.form.get('appointment_time')
    reason = request.form.get('reason', '')
    
    # Ici, vous intégrerez votre système de rendez-vous
    print(f"📅 Rendez-vous planifié pour le {appointment_date} à {appointment_time}")
    print(f"👤 Patient ID: {patient_id}")
    print(f"📝 Motif: {reason}")
    
    flash('Rendez-vous planifié avec succès', 'success')
    return redirect(url_for('doctor_appointments'))
@app.route('/test_patients')
def test_patients():
    """Route de test pour vérifier les patients"""
    patients = Patient.query.all()
    
    result = f"<h1>Test Patients</h1>"
    result += f"<p>Nombre de patients trouvés: {len(patients)}</p>"
    
    for patient in patients:
        user = patient.user
        analyses = Analysis.query.filter_by(patient_id=user.id).all()
        
        result += f"""
        <div style='border: 1px solid #ccc; padding: 10px; margin: 10px;'>
            <h3>{user.first_name} {user.last_name}</h3>
            <p>Email: {user.email}</p>
            <p>Téléphone: {patient.phone}</p>
            <p>Date de naissance: {patient.date_of_birth}</p>
            <p>Nombre d'analyses: {len(analyses)}</p>
        </div>
        """
    
    if len(patients) == 0:
        result += "<p style='color: red;'>AUCUN PATIENT TROUVÉ DANS LA BASE !</p>"
        result += "<p>Créez d'abord un patient via le formulaire d'inscription.</p>"
    
    result += "<br><a href='/'>Retour à l'accueil</a>"
    
    return result
## ------------------------
# RENDEZ-VOUS PATIENT
# ------------------------

@app.route('/patient/appointments')
@login_required
@patient_required
def patient_appointments():
    """Page des rendez-vous pour le patient"""
    today = datetime.now().strftime('%Y-%m-%d')
    return render_template('patient_appointments.html', 
                         current_user=current_user,
                         today=today)

# ⚠️ CHANGEZ LE NOM DE CETTE FONCTION ⚠️
@app.route('/patient/schedule_appointment', methods=['POST'])
@login_required
@patient_required
def patient_schedule_appointment():  # ✅ CHANGÉ ICI
    """Prendre un nouveau rendez-vous (PATIENT)"""
    doctor_id = request.form.get('doctor_id')
    appointment_date = request.form.get('appointment_date')
    appointment_time = request.form.get('appointment_time')
    reason = request.form.get('reason', '')
    
    # Log du rendez-vous
    print(f"📅 Nouveau rendez-vous PATIENT:")
    print(f"👤 Patient: {current_user.first_name} {current_user.last_name}")
    print(f"👨‍⚕️ Médecin ID: {doctor_id}")
    print(f"📅 Date: {appointment_date} à {appointment_time}")
    print(f"📝 Motif: {reason}")
    
    flash('Rendez-vous pris avec succès!', 'success')
    return redirect(url_for('patient_appointments'))

# ------------------------
# RENDEZ-VOUS DOCTEUR (EXISTANT)
# ------------------------

@app.route('/doctor/schedule_appointment', methods=['POST'])
@login_required
@doctor_required
def doctor_schedule_appointment():  # ✅ DOCTEUR A SON PROPRE NOM
    """Planifier un rendez-vous (DOCTEUR)"""
    patient_id = request.form.get('patient_id')
    appointment_date = request.form.get('appointment_date')
    appointment_time = request.form.get('appointment_time')
    reason = request.form.get('reason', '')
    
    # Ici, vous intégrerez votre système de rendez-vous
    print(f"📅 Rendez-vous planifié par DOCTEUR:")
    print(f"👤 Patient ID: {patient_id}")
    print(f"📅 Date: {appointment_date} à {appointment_time}")
    print(f"📝 Motif: {reason}")
    
    flash('Rendez-vous planifié avec succès', 'success')
    return redirect(url_for('doctor_appointments'))
# Route pour MODIFIER une consultation
@app.route('/patient/edit_appointment/<int:appointment_id>')
@login_required
@patient_required
def edit_appointment(appointment_id):
    appointment = Appointment.query.get_or_404(appointment_id)
    doctors = User.query.filter_by(user_type='doctor').all()
    return render_template('edit_appointment.html', 
                         appointment=appointment, 
                         doctors=doctors,
                         current_user=current_user)

# Route pour METTRE À JOUR une consultation
@app.route('/patient/update_appointment/<int:appointment_id>', methods=['POST'])
@login_required
@patient_required
def update_appointment(appointment_id):
    appointment = Appointment.query.get_or_404(appointment_id)
    
    appointment.doctor_id = request.form.get('doctor_id')
    appointment.appointment_date = datetime.strptime(request.form.get('appointment_date'), '%Y-%m-%d').date()
    appointment.appointment_time = datetime.strptime(request.form.get('appointment_time'), '%H:%M').time()
    appointment.reason = request.form.get('reason')
    
    db.session.commit()
    flash('Consultation modifiée avec succès', 'success')
    return redirect(url_for('patient_appointments'))

# Route pour SUPPRIMER une consultation
@app.route('/patient/delete_appointment/<int:appointment_id>', methods=['POST'])
@login_required
@patient_required
def delete_appointment(appointment_id):
    appointment = Appointment.query.get_or_404(appointment_id)
    db.session.delete(appointment)
    db.session.commit()
    flash('Consultation supprimée avec succès', 'success')
    return redirect(url_for('patient_appointments'))

# ------------------------
# Run
# ------------------------
if __name__=='__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)