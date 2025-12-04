# routes/auth.py

from flask import Blueprint, request, jsonify, make_response
from lib.mongodb import get_database
from lib.auth import verify_password, generate_token, hash_password
from datetime import datetime
import traceback

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['POST'])
def login():
    """User login endpoint"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body must be valid JSON'}), 400

        username = data.get('username')
        password = data.get('password')
        role = data.get('role')
        
        if not all([username, password, role]):
            return jsonify({'error': 'Missing username, password, or role'}), 400
        
        db = get_database()
        users_collection = db['users']
        user = users_collection.find_one({'username': username, 'role': role})
        
        if not user or not verify_password(password, user.get('password', '')):
            return jsonify({'error': 'Invalid credentials'}), 401
        
        user_data = {
            'id': str(user['_id']),
            'username': user['username'],
            'fullName': user['fullName'],
            'email': user['email'],
            'role': user['role']
        }
        
        token = generate_token(str(user['_id']), user['role'])
        
        response = make_response(jsonify({
            'user': user_data,
            'token': token
        }))
        response.set_cookie(
            'token',
            token,
            httponly=True,
            secure=False,
            samesite='Lax',
            max_age=3600,
            path='/'
        )
        print(f"✅ LOGIN SUCCESS: Token cookie set for user '{username}' (role: {role})")
        return response
        
    except Exception as error:
        print("=== LOGIN ERROR ===")
        traceback.print_exc()
        return jsonify({'error': 'Internal server error'}), 500

@auth_bp.route('/signup', methods=['POST'])
def signup():
    """User registration endpoint"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body must be valid JSON'}), 400

        username = data.get('username')
        email = data.get('email')
        password = data.get('password')
        full_name = data.get('fullName')
        role = data.get('role', 'customer')
        
        if not all([username, email, password, full_name]):
            return jsonify({'error': 'Missing required fields: username, email, password, fullName'}), 400
        
        db = get_database()
        users_collection = db['users']
        
        if users_collection.find_one({'username': username}):
            return jsonify({'error': 'Username already exists'}), 400
        if users_collection.find_one({'email': email}):
            return jsonify({'error': 'Email already in use'}), 400
        
        hashed_password = hash_password(password)
        
        # Base user document
        user_doc = {
            'username': username,
            'email': email,
            'password': hashed_password,
            'fullName': full_name,
            'role': role,
            'createdAt': datetime.utcnow()
        }
        
        # Add provider-specific fields if role is provider
        if role == 'provider':
            user_doc['is_verified'] = False  # Explicitly set to False for pending verification
            user_doc['services_offered'] = data.get('services_offered', [])  # Services from signup form
            user_doc['location'] = data.get('location', '')  # Location from signup form
            user_doc['description'] = data.get('description', '')  # Description from signup form
            user_doc['hourly_rate'] = data.get('hourly_rate', 0)  # Hourly rate from signup form
            user_doc['service_radius'] = data.get('service_radius', 0)  # Service radius from signup form
            user_doc['equipment'] = data.get('equipment', '')  # Equipment from signup form
            user_doc['rating'] = 0  # Initialize rating
        
        result = users_collection.insert_one(user_doc)
        
        user = {
            'id': str(result.inserted_id),
            'username': username,
            'fullName': full_name,
            'email': email,
            'role': role
        }
        
        token = generate_token(str(result.inserted_id), role)
        
        response = make_response(jsonify({
            'user': user,
            'token': token
        }))
        response.set_cookie(
            'token',
            token,
            httponly=True,
            secure=False,
            samesite='Lax',
            max_age=3600,
            path='/'
        )
        print(f"✅ SIGNUP SUCCESS: Token cookie set for user '{username}' (role: {role})")
        return response
        
    except Exception as error:
        print("=== SIGNUP ERROR ===")
        traceback.print_exc()
        return jsonify({'error': 'Internal server error'}), 500

# ✅ NEW: Logout endpoint
@auth_bp.route('/logout', methods=['POST'])
def logout():
    """User logout endpoint"""
    try:
        response = jsonify({'message': 'Logged out successfully'})
        # Clear the token cookie by setting expiration to past date
        response.set_cookie(
            'token',
            '',
            expires=0,
            path='/',
            secure=False,
            samesite='Lax'
        )
        print("✅ LOGOUT SUCCESS: Token cookie cleared")
        return response
    except Exception as error:
        print("=== LOGOUT ERROR ===")
        traceback.print_exc()
        return jsonify({'error': 'Logout failed'}), 500