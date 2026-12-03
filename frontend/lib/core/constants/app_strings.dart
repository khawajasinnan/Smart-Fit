/// SmartFit — All UI strings centralized
class AppStrings {
  AppStrings._();

  // ─── App ───
  static const String appName = 'SmartFit';
  static const String appTagline = 'Dress Smart. Feel Amazing.';

  /// Project contact (also used by the scraper's User-Agent).
  static const String supportEmail = 'smartfit.pk1@gmail.com';

  // ─── Splash ───
  static const String splashSubtitle = 'AI-Powered Style, Tailored to You';

  // ─── Onboarding ───
  static const String onboardingTitle1 = 'Discover Your Style';
  static const String onboardingDesc1 =
      'Let our AI analyze your features and preferences to create your unique style profile.';
  static const String onboardingTitle2 = 'Virtual Try-On';
  static const String onboardingDesc2 =
      'See how outfits look on you before buying with our advanced 2D virtual fitting room.';
  static const String onboardingTitle3 = 'Smart Recommendations';
  static const String onboardingDesc3 =
      'Get personalized outfit suggestions that match your body type, skin tone, and style preferences.';
  static const String skip = 'Skip';
  static const String next = 'Next';
  static const String getStarted = 'Get Started';

  // ─── Auth ───
  static const String login = 'Log In';
  static const String register = 'Create Account';
  static const String welcomeBack = 'Welcome Back';
  static const String loginSubtitle = 'Sign in to continue your style journey';
  static const String createAccount = 'Create Your Account';
  static const String registerSubtitle = 'Join SmartFit and discover your perfect style';
  static const String email = 'Email';
  static const String password = 'Password';
  static const String confirmPassword = 'Confirm Password';
  static const String fullName = 'Full Name';
  static const String dateOfBirth = 'Date of Birth';
  static const String forgotPassword = 'Forgot Password?';
  static const String forgotPasswordTitle = 'Reset Password';
  static const String forgotPasswordSubtitle =
      'Enter your email and we\'ll send you a link to reset your password.';
  static const String rememberMe = 'Remember me';
  static const String orContinueWith = 'or continue with';
  static const String dontHaveAccount = 'Don\'t have an account? ';
  static const String alreadyHaveAccount = 'Already have an account? ';
  static const String signUp = 'Sign Up';
  static const String signIn = 'Sign In';
  static const String agreeToTerms = 'I agree to the ';
  static const String termsOfService = 'Terms of Service';
  static const String and = ' and ';
  static const String privacyPolicy = 'Privacy Policy';
  static const String sendResetLink = 'Send Reset Link';
  static const String sendOtpCode = 'OTP Code';
  static const String backToLogin = 'Back to Login';
  static const String checkYourEmail = 'Check Your Email';
  static const String resetEmailSent =
      'We\'ve sent a password reset link to your email. Please check your inbox.';
  static const String resendIn = 'Resend in';
  static const String resendEmail = 'Resend Email';
  static const String continueWithGoogle = 'Google';
  static const String continueWithFacebook = 'Facebook';
  static const String useBiometrics = 'Use biometric login';

  // ─── Validation ───
  static const String emailRequired = 'Email is required';
  static const String emailInvalid = 'Please enter a valid email';
  static const String passwordRequired = 'Password is required';
  static const String passwordTooShort = 'Password must be at least 8 characters';
  static const String passwordMustHaveUpper = 'Must contain an uppercase letter';
  static const String passwordMustHaveLower = 'Must contain a lowercase letter';
  static const String passwordMustHaveNumber = 'Must contain a number';
  static const String passwordMustHaveSpecial = 'Must contain a special character';
  static const String passwordsDoNotMatch = 'Passwords do not match';
  static const String nameRequired = 'Full name is required';
  static const String dobRequired = 'Date of birth is required';
  static const String mustBe15 = 'You must be at least 15 years old to use SmartFit.';
  static const String acceptTerms = 'Please accept terms and conditions';
    static const String phoneRequired = 'Phone number is required';
    static const String phoneInvalid = 'Please enter your 11-digit Pakistani mobile number starting with 03 (e.g. 03001234567)';

  // ─── OTP / Verification ───
  static const String verifyEmail = 'Verify Your Email';
  static const String otpSent = 'A verification email has been sent to';
  static const String otpInstruction = 'Please check your inbox and verify your email to continue.';

  // ─── Profile Setup ───
  static const String profileSetupTitle = 'Set Up Your Profile';
  static const String profileSetupSubtitle =
      'Help us understand your style. This takes about 2 minutes.';
  static const String step1Title = 'Upload Your Photo';
  static const String step1Subtitle = 'This helps our AI analyze your features';
  static const String step2Title = 'Body Details';
  static const String step2Subtitle = 'Tell us about your body type';
  static const String step3Title = 'Style Preferences';
  static const String step3Subtitle = 'What\'s your fashion personality?';
  static const String step4Title = 'Review & Complete';
  static const String step4Subtitle = 'Make sure everything looks good';
  static const String uploadPhoto = 'Upload Photo';
  static const String takePhoto = 'Take Photo';
  static const String chooseFromGallery = 'Choose from Gallery';
  static const String photoGuidelines = 'Stand in good lighting, face the camera, wear fitted clothes';
  static const String gender = 'Gender';
  static const String height = 'Height';
  static const String weight = 'Weight';
  static const String bodyType = 'Body Type';
  static const String skinTone = 'Skin Tone';
  static const String selectGender = 'Select your gender';
  static const String male = 'Male';
  static const String female = 'Female';
  static const String nonBinary = 'Non-Binary';
  static const String stylePreferences = 'Style Preferences';
  static const String colorPalette = 'Preferred Colors';
  static const String budgetRange = 'Budget Range';
  static const String occasions = 'Occasions';
  static const String completeProfile = 'Complete Profile';
  static const String continueText = 'Continue';
  static const String previous = 'Previous';

  // ─── Chat ───
  static const String aiStylist = 'AI Stylist';
  static const String chatPlaceholder = 'Ask me about fashion...';
  static const String welcomeChat =
      'Hi! I\'m your AI Fashion Stylist. Let\'s find the perfect outfit for you. What occasion are you dressing for?';
  static const String uploadImage = 'Upload Image';

  // ─── Analysis ───
  static const String analyzingProfile = 'Analyzing Your Profile';
  static const String analyzingBody = 'Scanning body measurements...';
  static const String analyzingFace = 'Detecting face shape...';
  static const String analyzingSkin = 'Analyzing skin tone...';
  static const String analyzingStyle = 'Computing style match...';
  static const String analysisComplete = 'Analysis Complete!';

  // ─── Recommendations ───
  static const String recommendations = 'Recommended For You';
  static const String fitScore = 'Fit Score';
  static const String overallFitScore = 'Overall Fit Score';
  static const String tryOn = 'Try On';
  static const String virtualTryOn = 'Virtual Try-On';
  static const String addToWardrobe = 'Add to Wardrobe';
  static const String filterAll = 'All';
  static const String filterTops = 'Tops';
  static const String filterBottoms = 'Bottoms';
  static const String filterDresses = 'Dresses';
  static const String filterShoes = 'Shoes';
  static const String filterAccessories = 'Accessories';

  // ─── Feedback ───
  static const String howWasExperience = 'How was your experience?';
  static const String feedbackPlaceholder = 'Tell us what you think...';
  static const String submitFeedback = 'Submit Feedback';
  static const String thankYou = 'Thank You!';
  static const String feedbackReceived = 'Your feedback helps us improve recommendations.';

  // ─── Errors ───
  static const String somethingWentWrong = 'Something went wrong';
  static const String noInternet = 'No internet connection';
  static const String tryAgain = 'Try Again';
  static const String sessionExpired = 'Session expired. Please login again.';
}
