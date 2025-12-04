# routes/admin.py
from flask import Blueprint, request, jsonify
from lib.mongodb import get_database
from lib.decorators import admin_required, token_required
from datetime import datetime, timedelta
from bson.objectid import ObjectId

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/providers/pending', methods=['GET'])
@token_required
@admin_required
def get_pending_providers():
    """Get all pending (unverified) providers"""
    try:
        db = get_database()
        # Get providers that are not verified and not rejected
        # This query finds all providers where is_verified is not True and is_rejected is not True
        providers = list(db.users.find({
            'role': 'provider',
            '$and': [
                {
                    '$or': [
                        {'is_verified': {'$exists': False}},
                        {'is_verified': False},
                        {'is_verified': None}
                    ]
                },
                {
                    '$or': [
                        {'is_rejected': {'$exists': False}},
                        {'is_rejected': False},
                        {'is_rejected': None}
                    ]
                }
            ]
        }, {'password': 0}).sort('createdAt', -1))  # Sort by newest first
        
        # Convert ObjectId to string and format response
        for provider in providers:
            provider['_id'] = str(provider['_id'])
            provider['services_offered'] = provider.get('services_offered', [])
            provider['location'] = provider.get('location', 'Not specified')
            provider['description'] = provider.get('description', 'No description')
            provider['hourly_rate'] = provider.get('hourly_rate', 0)
            # Ensure createdAt is serializable
            if 'createdAt' in provider and provider['createdAt']:
                provider['createdAt'] = provider['createdAt'].isoformat() if hasattr(provider['createdAt'], 'isoformat') else str(provider['createdAt'])
        
        return jsonify(providers), 200
    except Exception as e:
        print(f"Error fetching pending providers: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to fetch pending providers: {str(e)}'}), 500

@admin_bp.route('/providers/verified', methods=['GET'])
@token_required
@admin_required
def get_verified_providers():
    """Get all verified providers"""
    try:
        db = get_database()
        providers = list(db.users.find({
            'role': 'provider',
            'is_verified': True
        }, {'password': 0}).sort('verified_at', -1))  # Sort by verification date
        
        # Convert ObjectId to string and calculate stats
        for provider in providers:
            provider_id = provider['_id']  # Keep as ObjectId for query
            provider['_id'] = str(provider_id)  # Convert to string for JSON
            provider['services_offered'] = provider.get('services_offered', [])
            provider['location'] = provider.get('location', 'Not specified')
            
            # Calculate rating from completed bookings (use ObjectId for query)
            bookings = list(db.bookings.find({
                'provider_id': provider_id,
                'status': 'completed',
                'rating': {'$exists': True, '$ne': None}
            }))
            
            if bookings:
                total_rating = sum(b.get('rating', 0) for b in bookings)
                provider['rating'] = round(total_rating / len(bookings), 1)
                provider['total_jobs'] = len(bookings)
            else:
                provider['rating'] = 0
                provider['total_jobs'] = 0
            
            # Ensure dates are serializable
            if 'verified_at' in provider and provider['verified_at']:
                provider['verified_at'] = provider['verified_at'].isoformat() if hasattr(provider['verified_at'], 'isoformat') else str(provider['verified_at'])
        
        return jsonify(providers), 200
    except Exception as e:
        print(f"Error fetching verified providers: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to fetch verified providers: {str(e)}'}), 500

@admin_bp.route('/providers/<provider_id>', methods=['GET'])
@token_required
@admin_required
def get_provider_details(provider_id):
    """Get detailed information about a specific provider"""
    try:
        db = get_database()
        provider = db.users.find_one(
            {'_id': ObjectId(provider_id), 'role': 'provider'},
            {'password': 0}
        )
        
        if not provider:
            return jsonify({'error': 'Provider not found'}), 404
        
        # Convert ObjectId to string
        provider['_id'] = str(provider['_id'])
        provider['services_offered'] = provider.get('services_offered', [])
        provider['location'] = provider.get('location', 'Not specified')
        provider['description'] = provider.get('description', 'No description provided')
        provider['hourly_rate'] = provider.get('hourly_rate', 0)
        
        # Format dates
        if 'createdAt' in provider and provider['createdAt']:
            provider['createdAt'] = provider['createdAt'].isoformat() if hasattr(provider['createdAt'], 'isoformat') else str(provider['createdAt'])
        if 'verified_at' in provider and provider['verified_at']:
            provider['verified_at'] = provider['verified_at'].isoformat() if hasattr(provider['verified_at'], 'isoformat') else str(provider['verified_at'])
        
        return jsonify(provider), 200
    except Exception as e:
        print(f"Error fetching provider details: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to fetch provider details: {str(e)}'}), 500

@admin_bp.route('/verify-provider/<provider_id>', methods=['POST'])
@token_required
@admin_required
def verify_provider(provider_id):
    """Admin verifies a provider"""
    try:
        db = get_database()
        result = db.users.update_one(
            {'_id': ObjectId(provider_id), 'role': 'provider'},
            {'$set': {'is_verified': True, 'verified_at': datetime.utcnow(), 'rejection_reason': None}}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Provider not found'}), 404
        return jsonify({'message': 'Provider verified'}), 200
    except Exception as e:
        print(f"Error verifying provider: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to verify provider: {str(e)}'}), 500

@admin_bp.route('/reject-provider/<provider_id>', methods=['POST'])
@token_required
@admin_required
def reject_provider(provider_id):
    """Admin rejects a provider with a reason"""
    try:
        data = request.get_json()
        rejection_reason = data.get('reason', 'No reason provided')
        
        if not rejection_reason or rejection_reason.strip() == '':
            return jsonify({'error': 'Rejection reason is required'}), 400
        
        db = get_database()
        result = db.users.update_one(
            {'_id': ObjectId(provider_id), 'role': 'provider'},
            {'$set': {
                'is_verified': False,
                'is_rejected': True,
                'rejection_reason': rejection_reason,
                'rejected_at': datetime.utcnow()
            }}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Provider not found'}), 404
        return jsonify({'message': 'Provider rejected'}), 200
    except Exception as e:
        print(f"Error rejecting provider: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to reject provider: {str(e)}'}), 500

@admin_bp.route('/delete-provider/<provider_id>', methods=['DELETE'])
@token_required
@admin_required
def delete_provider(provider_id):
    """Admin deletes a provider account"""
    try:
        db = get_database()
        
        # Check if provider has any bookings
        bookings_count = db.bookings.count_documents({
            'provider_id': ObjectId(provider_id)
        })
        
        if bookings_count > 0:
            return jsonify({
                'error': f'Cannot delete provider with {bookings_count} booking(s). Please handle bookings first.'
            }), 400
        
        # Delete the provider
        result = db.users.delete_one({
            '_id': ObjectId(provider_id),
            'role': 'provider'
        })
        
        if result.deleted_count == 0:
            return jsonify({'error': 'Provider not found'}), 404
        
        return jsonify({'message': 'Provider deleted successfully'}), 200
    except Exception as e:
        print(f"Error deleting provider: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to delete provider: {str(e)}'}), 500

@admin_bp.route('/disputes', methods=['GET', 'POST'])
@token_required
def manage_disputes():
    """Get or create disputes"""
    db = get_database()
    if request.method == 'POST':
        # Allow customers to create disputes without admin_required
        data = request.get_json()
        dispute = {
            'booking_id': ObjectId(data['booking_id']),
            'customer_id': ObjectId(data['customer_id']),
            'provider_id': ObjectId(data['provider_id']),
            'description': data['description'],
            'status': 'open',
            'created_at': datetime.utcnow()
        }
        result = db.disputes.insert_one(dispute)
        return jsonify({'dispute_id': str(result.inserted_id), 'message': 'Dispute submitted successfully'}), 201
    else:
        # GET - admin sees all, provider sees only their own
        role = request.current_user.get('role')
        user_id = request.current_user.get('user_id')
        
        if role == 'admin':
            disputes = list(db.disputes.find().sort('created_at', -1))
        elif role == 'provider':
            disputes = list(db.disputes.find({'provider_id': ObjectId(user_id)}).sort('created_at', -1))
        else:
            return jsonify({'error': 'Access denied'}), 403
        
        for dispute in disputes:
            dispute['_id'] = str(dispute['_id'])
            dispute['booking_id'] = str(dispute['booking_id'])
            dispute['customer_id'] = str(dispute['customer_id'])
            dispute['provider_id'] = str(dispute['provider_id'])
            # Add user names
            customer = db.users.find_one({'_id': ObjectId(dispute['customer_id'])})
            provider = db.users.find_one({'_id': ObjectId(dispute['provider_id'])})
            dispute['customer_name'] = customer['fullName'] if customer else 'Unknown'
            dispute['provider_name'] = provider['fullName'] if provider else 'Unknown'
        return jsonify(disputes), 200

@admin_bp.route('/reports', methods=['GET', 'POST'])
@token_required
def manage_reports():
    """Get or create reports"""
    db = get_database()
    if request.method == 'POST':
        # Allow customers to create reports without admin_required
        data = request.get_json()
        report = {
            'booking_id': ObjectId(data['booking_id']),
            'customer_id': ObjectId(data['customer_id']),
            'provider_id': ObjectId(data['provider_id']),
            'details': data.get('details', ''),
            'type': data.get('type', 'service_report'),
            'status': 'pending',
            'created_at': datetime.utcnow()
        }
        result = db.reports.insert_one(report)
        return jsonify({'report_id': str(result.inserted_id), 'message': 'Report submitted successfully'}), 201
    else:
        # GET - admin sees all, provider sees only their own
        role = request.current_user.get('role')
        user_id = request.current_user.get('user_id')
        
        if role == 'admin':
            reports = list(db.reports.find().sort('created_at', -1))
        elif role == 'provider':
            reports = list(db.reports.find({'provider_id': ObjectId(user_id)}).sort('created_at', -1))
        else:
            return jsonify({'error': 'Access denied'}), 403
        
        for report in reports:
            report['_id'] = str(report['_id'])
            report['booking_id'] = str(report['booking_id'])
            report['customer_id'] = str(report['customer_id'])
            report['provider_id'] = str(report['provider_id'])
            # Add user names
            customer = db.users.find_one({'_id': ObjectId(report['customer_id'])})
            provider = db.users.find_one({'_id': ObjectId(report['provider_id'])})
            report['customer_name'] = customer['fullName'] if customer else 'Unknown'
            report['provider_name'] = provider.get('username', provider.get('fullName', 'Unknown')) if provider else 'Unknown'
            report['provider_company_name'] = provider.get('username', 'Unknown') if provider else 'Unknown'
            report['provider_owner_name'] = provider.get('fullName', 'Unknown') if provider else 'Unknown'
        return jsonify(reports), 200

@admin_bp.route('/disputes/<dispute_id>', methods=['GET'])
@token_required
def get_dispute(dispute_id):
    """Get dispute details"""
    try:
        db = get_database()
        role = request.current_user.get('role')
        user_id = request.current_user.get('user_id')
        
        dispute = db.disputes.find_one({'_id': ObjectId(dispute_id)})
        if not dispute:
            return jsonify({'error': 'Dispute not found'}), 404
        
        # Check access: admin can see all, provider can only see their own
        if role == 'provider' and str(dispute['provider_id']) != user_id:
            return jsonify({'error': 'Access denied'}), 403
        
        dispute['_id'] = str(dispute['_id'])
        dispute['booking_id'] = str(dispute['booking_id'])
        dispute['customer_id'] = str(dispute['customer_id'])
        dispute['provider_id'] = str(dispute['provider_id'])
        
        # Add user names and booking details
        customer = db.users.find_one({'_id': ObjectId(dispute['customer_id'])})
        provider = db.users.find_one({'_id': ObjectId(dispute['provider_id'])})
        booking = db.bookings.find_one({'_id': ObjectId(dispute['booking_id'])})
        
        dispute['customer_name'] = customer['fullName'] if customer else 'Unknown'
        dispute['customer_email'] = customer.get('email', '') if customer else ''
        dispute['provider_name'] = provider.get('username', provider.get('fullName', 'Unknown')) if provider else 'Unknown'
        dispute['provider_company_name'] = provider.get('username', 'Unknown') if provider else 'Unknown'
        dispute['provider_owner_name'] = provider.get('fullName', 'Unknown') if provider else 'Unknown'
        
        if booking:
            dispute['booking_details'] = {
                'service_type': booking.get('service_type', ''),
                'booking_time': booking.get('booking_time', '').isoformat() if booking.get('booking_time') else '',
                'service_address': booking.get('service_address', ''),
                'price': booking.get('price', 0),
                'final_price': booking.get('final_price', 0)
            }
        
        return jsonify(dispute), 200
    except Exception as e:
        print(f"Error fetching dispute: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to fetch dispute: {str(e)}'}), 500

@admin_bp.route('/reports/<report_id>', methods=['GET'])
@token_required
def get_report(report_id):
    """Get report details"""
    try:
        db = get_database()
        role = request.current_user.get('role')
        user_id = request.current_user.get('user_id')
        
        report = db.reports.find_one({'_id': ObjectId(report_id)})
        if not report:
            return jsonify({'error': 'Report not found'}), 404
        
        # Check access: admin can see all, provider can only see their own
        if role == 'provider' and str(report['provider_id']) != user_id:
            return jsonify({'error': 'Access denied'}), 403
        
        report['_id'] = str(report['_id'])
        report['booking_id'] = str(report['booking_id'])
        report['customer_id'] = str(report['customer_id'])
        report['provider_id'] = str(report['provider_id'])
        
        # Add user names and booking details
        customer = db.users.find_one({'_id': ObjectId(report['customer_id'])})
        provider = db.users.find_one({'_id': ObjectId(report['provider_id'])})
        booking = db.bookings.find_one({'_id': ObjectId(report['booking_id'])})
        
        report['customer_name'] = customer['fullName'] if customer else 'Unknown'
        report['customer_email'] = customer.get('email', '') if customer else ''
        report['provider_name'] = provider.get('username', provider.get('fullName', 'Unknown')) if provider else 'Unknown'
        report['provider_company_name'] = provider.get('username', 'Unknown') if provider else 'Unknown'
        report['provider_owner_name'] = provider.get('fullName', 'Unknown') if provider else 'Unknown'
        
        if booking:
            report['booking_details'] = {
                'service_type': booking.get('service_type', ''),
                'booking_time': booking.get('booking_time', '').isoformat() if booking.get('booking_time') else '',
                'service_address': booking.get('service_address', ''),
                'price': booking.get('price', 0),
                'final_price': booking.get('final_price', 0)
            }
        
        # Ensure checked fields are properly serialized
        if 'checked_at' in report and report['checked_at']:
            report['checked_at'] = report['checked_at'].isoformat()
        if 'created_at' in report and report['created_at']:
            report['created_at'] = report['created_at'].isoformat()
        
        # Ensure checked field exists (default to False)
        if 'checked' not in report:
            report['checked'] = False
        
        return jsonify(report), 200
    except Exception as e:
        print(f"Error fetching report: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to fetch report: {str(e)}'}), 500

@admin_bp.route('/reports/<report_id>/check', methods=['POST'])
@token_required
@admin_required
def check_report(report_id):
    """Admin marks a report as checked/reviewed"""
    try:
        db = get_database()
        data = request.get_json() or {}
        notes = data.get('notes', '')
        
        result = db.reports.update_one(
            {'_id': ObjectId(report_id)},
            {'$set': {
                'checked': True,
                'checked_at': datetime.utcnow(),
                'checked_by': request.current_user['user_id'],
                'check_notes': notes
            }}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Report not found'}), 404
        return jsonify({'message': 'Report marked as checked successfully'}), 200
    except Exception as e:
        print(f"Error checking report: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to check report: {str(e)}'}), 500

@admin_bp.route('/disputes/<dispute_id>/resolve', methods=['POST'])
@token_required
@admin_required
def resolve_dispute(dispute_id):
    """Admin resolves a dispute"""
    try:
        db = get_database()
        data = request.get_json() or {}
        resolution_notes = data.get('resolution_notes', '')
        
        result = db.disputes.update_one(
            {'_id': ObjectId(dispute_id)},
            {'$set': {
                'status': 'resolved',
                'resolved_at': datetime.utcnow(),
                'resolved_by': request.current_user['user_id'],
                'resolution_notes': resolution_notes
            }}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Dispute not found'}), 404
        return jsonify({'message': 'Dispute resolved successfully'}), 200
    except Exception as e:
        print(f"Error resolving dispute: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to resolve dispute: {str(e)}'}), 500

@admin_bp.route('/disputes/<dispute_id>/response', methods=['POST'])
@token_required
def add_dispute_response(dispute_id):
    """Provider adds response to a dispute"""
    try:
        db = get_database()
        data = request.get_json()
        response_text = data.get('response', '')
        
        if not response_text:
            return jsonify({'error': 'Response text is required'}), 400
        
        role = request.current_user.get('role')
        user_id = request.current_user.get('user_id')
        
        dispute = db.disputes.find_one({'_id': ObjectId(dispute_id)})
        if not dispute:
            return jsonify({'error': 'Dispute not found'}), 404
        
        # Only provider can respond to their own disputes
        if role != 'provider' or str(dispute['provider_id']) != user_id:
            return jsonify({'error': 'Access denied'}), 403
        
        # Add response to dispute
        result = db.disputes.update_one(
            {'_id': ObjectId(dispute_id)},
            {'$push': {
                'responses': {
                    'text': response_text,
                    'responded_by': user_id,
                    'responded_at': datetime.utcnow()
                }
            }}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Dispute not found'}), 404
        return jsonify({'message': 'Response added successfully'}), 200
    except Exception as e:
        print(f"Error adding dispute response: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to add response: {str(e)}'}), 500

@admin_bp.route('/reports/daily-bookings', methods=['GET'])
@token_required
@admin_required
def daily_bookings_report():
    """Generate daily bookings report"""
    db = get_database()
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    bookings = list(db.bookings.find({'created_at': {'$gte': today}}))
    
    # Enhance with customer/provider names
    for booking in bookings:
        customer = db.users.find_one({'_id': booking['customer_id']})
        provider = db.users.find_one({'_id': booking['provider_id']})
        booking['customer_name'] = customer['fullName'] if customer else 'Unknown'
        booking['provider_name'] = provider['fullName'] if provider else 'Unknown'
        booking['_id'] = str(booking['_id'])
        booking['customer_id'] = str(booking['customer_id'])
        booking['provider_id'] = str(booking['provider_id'])
    
    return jsonify(bookings), 200

@admin_bp.route('/reports/provider-activity', methods=['GET'])
@token_required
@admin_required
def provider_activity_report():
    """Provider activity report"""
    db = get_database()
    providers = list(db.users.find({'role': 'provider'}))
    
    report = []
    for provider in providers:
        bookings = list(db.bookings.find({
            'provider_id': provider['_id'],
            'status': 'completed'
        }))
        
        total_jobs = len(bookings)
        if total_jobs > 0:
            avg_rating = sum(b.get('rating', 0) for b in bookings) / total_jobs
        else:
            avg_rating = 0
            
        report.append({
            'provider_id': str(provider['_id']),
            'provider_name': provider['fullName'],
            'total_jobs': total_jobs,
            'avg_rating': round(avg_rating, 2)
        })
    
    return jsonify(report), 200

@admin_bp.route('/dashboard/stats', methods=['GET'])
@token_required
@admin_required
def dashboard_stats():
    """Get dashboard statistics for admin"""
    db = get_database()
    
    # Total bookings (all time)
    total_bookings = db.bookings.count_documents({})
    
    # Active providers (verified providers)
    active_providers = db.users.count_documents({'role': 'provider', 'is_verified': True})
    
    # Total customers
    total_customers = db.users.count_documents({'role': 'customer'})
    
    # Open disputes
    open_disputes = db.disputes.count_documents({'status': 'open'})
    
    return jsonify({
        'total_bookings': total_bookings,
        'active_providers': active_providers,
        'total_customers': total_customers,
        'open_disputes': open_disputes
    }), 200