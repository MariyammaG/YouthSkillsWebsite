document.getElementById("resumeForm").addEventListener("submit", function(event) {
    event.preventDefault();

    const name = document.getElementById("name").value;
    const email = document.getElementById("email").value;
    const phone = document.getElementById("phone").value;
    const address = document.getElementById("address").value;
    const photo = document.getElementById("photo");
    const photoURL = photo.files[0] ? URL.createObjectURL(photo.files[0]) : "";
    const college = document.getElementById("college").value;
    const course = document.getElementById("course").value;
    const year = document.getElementById("year").value;
    const objective = document.getElementById("objective").value;
    const skills = document.getElementById("skills").value;
    const projects = document.getElementById("projects").value;
    const certifications = document.getElementById("certifications").value;

    const resumeWindow = window.open("", "_blank");

    resumeWindow.document.write(`
        <html>
        <head>
            <title>My Resume</title>
            <style>
                body {
                    font-family: Arial;
                    margin: 40px;
                    line-height: 1.6;
                }
                h1 {
                    color: #54318c;
                    text-align: center;
                }
                h2 {
                    color: #54318c;
                    border-bottom: 1px solid #ccc;
                }
                button {
                    padding: 10px 20px;
                    background: #54318c;
                    color: white;
                    border: none;
                    cursor: pointer;
                }
                @media print {
                    button { display: none; }
                }
            </style>
        </head>
        <body>
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <div>
                    <h1>${name}</h1>
                    <p>${email} | ${phone}</p>
                    <p>${address}</p>
                </div>

            ${photoURL ? `<img src="${photoURL}" style="width:120px;height:140px;object-fit:cover;border-radius:5px;">` : ""}
            </div>

            <h2>Career Objective</h2>
            <p>${objective}</p>

            <h2>Education</h2>
            <p>${college}</p>
            <p>${course} - ${year}</p>

            <h2>Technical Skills</h2>
            <p>${skills}</p>

            <h2>Projects</h2>
            <p>${projects}</p>

            <h2>Certifications</h2>
            <p>${certifications}</p>

            <button onclick="window.print()">Print / Save as PDF</button>
        </body>
        </html>
    `);

    resumeWindow.document.close();
});