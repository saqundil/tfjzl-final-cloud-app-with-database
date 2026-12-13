
import logging

from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views import generic
from django.contrib.auth.models import User
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from .models import Course, Enrollment, Question, Choice, Submission


logger = logging.getLogger(__name__)


# Submit exam
@login_required
@require_POST
def submit(request, course_id):

    course = get_object_or_404(Course, pk=course_id)

    user = request.user

    enrollment = get_object_or_404(
        Enrollment,
        user=user,
        course=course
    )

    submission = Submission.objects.create(
        enrollment=enrollment
    )

    choices = extract_answers(request)

    valid_choices = Choice.objects.filter(
        id__in=choices,
        question__course=course
    )

    submission.choices.set(valid_choices)

    return HttpResponseRedirect(
        reverse(
            'onlinecourse:show_exam_result',
            args=(course_id, submission.id)
        )
    )


# User registration
def registration_request(request):

    context = {}

    if request.method == 'GET':

        return render(
            request,
            'onlinecourse/user_registration_bootstrap.html',
            context
        )

    elif request.method == 'POST':

        username = request.POST['username']
        password = request.POST['psw']
        first_name = request.POST['firstname']
        last_name = request.POST['lastname']

        user_exist = User.objects.filter(
            username=username
        ).exists()

        if not user_exist:

            user = User.objects.create_user(
                username=username,
                first_name=first_name,
                last_name=last_name,
                password=password
            )

            login(request, user)

            return redirect("onlinecourse:index")

        else:

            context['message'] = "User already exists."

            return render(
                request,
                'onlinecourse/user_registration_bootstrap.html',
                context
            )


# User login
def login_request(request):

    context = {}

    if request.method == "POST":

        username = request.POST['username']
        password = request.POST['psw']

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            login(request, user)

            return redirect('onlinecourse:index')

        else:

            context['message'] = "Invalid username or password."

            return render(
                request,
                'onlinecourse/user_login_bootstrap.html',
                context
            )

    else:

        return render(
            request,
            'onlinecourse/user_login_bootstrap.html',
            context
        )


# User logout
def logout_request(request):

    logout(request)

    return redirect('onlinecourse:index')


# Check enrollment
def check_if_enrolled(user, course):

    is_enrolled = False

    if user.is_authenticated:

        num_results = Enrollment.objects.filter(
            user=user,
            course=course
        ).count()

        if num_results > 0:
            is_enrolled = True

    return is_enrolled


# Course list view
class CourseListView(generic.ListView):

    template_name = 'onlinecourse/course_list_bootstrap.html'

    context_object_name = 'course_list'

    def get_queryset(self):

        user = self.request.user

        courses = Course.objects.order_by(
            '-total_enrollment'
        )[:10]

        for course in courses:

            if user.is_authenticated:

                course.is_enrolled = check_if_enrolled(
                    user,
                    course
                )

        return courses


# Course detail view
class CourseDetailView(generic.DetailView):

    model = Course

    template_name = 'onlinecourse/course_detail_bootstrap.html'


# Enroll in course
@login_required
def enroll(request, course_id):

    course = get_object_or_404(
        Course,
        pk=course_id
    )

    is_enrolled = check_if_enrolled(
        request.user,
        course
    )

    if not is_enrolled:

        Enrollment.objects.create(
            user=request.user,
            course=course,
            mode='honor'
        )

        course.total_enrollment += 1

        course.save()

    return HttpResponseRedirect(
        reverse(
            'onlinecourse:course_details',
            args=(course.id,)
        )
    )


# Show exam result
@login_required
def show_exam_result(request, course_id, submission_id):

    course = get_object_or_404(
        Course,
        pk=course_id
    )

    submission = get_object_or_404(
        Submission,
        id=submission_id,
        enrollment__course=course,
        enrollment__user=request.user
    )

    choices = submission.choices.all()

    # Get selected choice IDs
    selected_ids = list(
        choices.values_list('id', flat=True)
    )

    total_score = 0

    total_possible_score = 0

    questions = course.question_set.all()

    question_results = []

    for question in questions:

        # Get selected choices for this question
        selected_choices = choices.filter(
            question=question
        )

        selected_question_ids = list(
            selected_choices.values_list(
                'id',
                flat=True
            )
        )

        # Get correct choices
        correct_choices = question.choice_set.filter(
            is_correct=True
        )

        # Check whether the answer is correct
        is_correct = question.is_get_score(
            selected_question_ids
        )

        # Calculate score
        earned_grade = 0

        if is_correct:

            earned_grade = question.grade

            total_score += question.grade

        total_possible_score += question.grade

        question_results.append({

            'question': question,

            'selected_choices': selected_choices,

            'correct_choices': correct_choices,

            'is_correct': is_correct,

            'grade': question.grade,

            'earned_grade': earned_grade,

        })

    # Calculate percentage
    percentage = 0

    if total_possible_score > 0:

        percentage = (
            total_score / total_possible_score
        ) * 100

    # Determine pass or fail
    is_passed = (
        percentage >= 50
        if total_possible_score > 0
        else False
    )

    # Result context
    context = {

        'course': course,

        'submission': submission,

        'grade': total_score,

        'total_score': total_score,

        'total_possible_score': total_possible_score,

        'percentage': round(percentage, 2),

        'is_passed': is_passed,

        'choices': choices,

        'selected_ids': selected_ids,

        'question_results': question_results,

    }

    return render(
        request,
        'onlinecourse/exam_result_bootstrap.html',
        context
    )


# Extract answers from exam form
def extract_answers(request):

    submitted_answers = []

    for key in request.POST:

        if key.startswith('choice'):

            values = request.POST.getlist(key)

            for value in values:

                try:

                    choice_id = int(value)

                    submitted_answers.append(choice_id)

                except (ValueError, TypeError):

                    continue

    return list(set(submitted_answers))
